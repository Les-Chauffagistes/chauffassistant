import asyncio
import json
from datetime import timedelta
from unittest.mock import AsyncMock

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from chauffassistant.drivers.sensor_providers import HTTPProvider, MQTTProvider
from chauffassistant.init import create_local_app
from chauffassistant.models.errors import APIError
from chauffassistant.models.protocol import now, stamp
from chauffassistant.models.sensor_sources import mapped, sample, validate
from chauffassistant.services.local import Local
from chauffassistant.services.sensor_sources import SensorManager

IEEE = "0x00124b0000000001"


def config(connector="mqtt", **patch):
    value = {"name": "Maison", "connector": connector}
    if connector in {"mqtt", "zigbee2mqtt"}:
        value |= {"host": "127.0.0.1"}
    else:
        value |= {"url": "http://127.0.0.1", "token": "example-token"}
    if connector in {"mqtt", "http"}:
        value["rules"] = [
            {"id": "salon", "name": "Salon", "topic": "home/salon", "temperature": "temperature"}
        ]
    return value | patch


@pytest.mark.parametrize(
    "patch",
    [
        {"connector": "unknown"},
        {"host": "mqtt://broker"},
        {"port": 0},
        {"tls": "false"},
        {"rules": []},
        {"rules": [{"id": "a", "name": "A", "topic": "x/#/bad", "temperature": "value"}]},
        {"rules": [{"id": "a", "name": "A", "topic": "x", "temperature": "__import__('os')"}]},
    ],
)
def test_source_validation_rejects_invalid_configuration(patch):
    with pytest.raises(APIError):
        validate(config(**patch))


def test_measurement_units_invalid_values_and_retained_timestamps():
    rule = {"id": "t", "name": "Temp", "temperature": "reading.value", "unit": "F"}
    reading = mapped(rule, {"reading": {"value": 68}}, retained=True)
    assert reading["temperature"] == 20 and reading["last_seen"] == ""
    assert mapped(rule, {"reading": {"value": 68}})["last_seen"]
    rule["timestamp"] = "time"
    assert mapped(rule, {"reading": {"value": 68}})["last_seen"] == ""
    assert mapped(rule, {"reading": {"value": 68}, "time": stamp(now() - timedelta(hours=1))})["last_seen"]
    assert sample("t", "Temp", 293.15, unit="K")["temperature"] == 20
    assert not sample("t", "Temp", "nan", fallback=True)["available"]
    assert not sample("t", "Temp", 200, fallback=True)["available"]
    assert not sample("t", "Temp", True, fallback=True)["last_seen"]
    future = sample("t", "Temp", 20, timestamp=stamp(now() + timedelta(hours=1)))
    assert not future["last_seen"] and not future["available"]


async def test_encrypted_secrets_import_ids_aliases_and_restart(tmp_path):
    manager = SensorManager(tmp_path)
    source = await manager.save_source(config(password="private-password"))
    identifier = source["id"]
    assert source["password_set"] and "password" not in source
    assert b"private-password" not in (tmp_path / "sources/devices.enc").read_bytes()
    record = sample("sensor-1", "Salon", 20, physical=IEEE, fallback=True)
    manager.receive(identifier, record)
    assert manager.list() == []  # Discovery never silently imports equipment.
    selected = manager.import_sensors(identifier, ["sensor-1"])
    manager.connection(identifier, True)
    assert selected == ["zigbee-" + IEEE]
    assert manager.list()[0]["state"] == "online"
    await manager.rename(selected[0], "Pièce de vie")
    await manager.save_source(config(password="", name="Renommée"), identifier)
    assert manager.sources[identifier]["password"] == "private-password"
    restarted = SensorManager(tmp_path)
    assert restarted.list()[0]["id"] == selected[0]
    assert restarted.list()[0]["name"] == "Pièce de vie"
    assert restarted.list()[0]["state"] == "offline"
    assert restarted.sources[identifier]["password"] == "private-password"
    await restarted.delete_source(identifier)
    assert restarted.list() == []


async def test_duplicates_and_invalid_or_older_readings_do_not_extend_freshness(tmp_path):
    manager = SensorManager(tmp_path)
    first = (await manager.save_source(config()))["id"]
    second = (await manager.save_source(config(name="Seconde source")))["id"]
    reading = sample("sensor", "Salon", 20, physical=IEEE, fallback=True)
    for identifier in (first, second):
        manager.receive(identifier, reading)
        manager.connection(identifier, True)
    manager.import_sensors(first, ["sensor"])
    assert manager.candidates_for(second)[0]["duplicate"]
    with pytest.raises(APIError):
        manager.import_sensors(second, ["sensor"])
    manager.receive(
        first, sample("sensor", "Salon", 50, physical=IEEE, timestamp=stamp(now() - timedelta(hours=1)))
    )
    assert manager.list()[0]["temperature"] == 20
    assert manager.list(now() + timedelta(minutes=16))[0]["state"] == "stale"
    manager.receive(first, sample("sensor", "Salon", "invalid", physical=IEEE, fallback=True))
    assert manager.list()[0]["state"] == "offline"


async def test_generic_mqtt_wildcards_and_z2m_discovery_are_passive():
    records, connections = [], []
    generic = MQTTProvider(
        validate(config(rules=[{"id": "t", "name": "Temp", "topic": "home/+/temp", "temperature": ""}]))
    )
    generic.message("home/salon/temp", b"21.5", False, records.append, connections.append)
    generic.message("unrelated/temp", b"99", False, records.append, connections.append)
    assert len(records) == 1 and records[0]["external_id"] == "t:home/salon/temp"
    assert records[0]["temperature"] == 21.5
    z2m = MQTTProvider(validate(config("zigbee2mqtt")))
    inventory = [
        {
            "type": "EndDevice",
            "ieee_address": IEEE,
            "friendly_name": "salon",
            "definition": {"exposes": [{"property": "temperature"}]},
        }
    ]
    records.clear()
    # Retained state can arrive before inventory; it must not become fresh by replay.
    z2m.message("zigbee2mqtt/salon", b'{"temperature":20}', True, records.append, connections.append)
    z2m.message(
        "zigbee2mqtt/bridge/devices", json.dumps(inventory).encode(), True, records.append, connections.append
    )
    assert records[-1]["temperature"] == 20 and not records[-1]["last_seen"]
    z2m.message(
        "zigbee2mqtt/salon",
        json.dumps({"temperature": 21, "last_seen": stamp()}).encode(),
        False,
        records.append,
        connections.append,
    )
    assert records[-1]["last_seen"]
    z2m.message(
        "zigbee2mqtt/salon/availability", b'{"state":"offline"}', True, records.append, connections.append
    )
    assert not records[-1]["available"]
    z2m.message("zigbee2mqtt/bridge/state", b'{"state":"offline"}', True, records.append, connections.append)
    assert connections[-1] is False
    inventory[0]["friendly_name"] = "salon-renomme"
    z2m.message(
        "zigbee2mqtt/bridge/devices", json.dumps(inventory).encode(), True, records.append, connections.append
    )
    assert records[-1]["external_id"] == IEEE


async def test_http_preview_import_assignment_rename_and_delete_via_api(tmp_path):
    seen = []

    async def data(request):
        seen.append(request.method)
        assert request.headers["Authorization"] == "Bearer http-secret"
        return web.json_response({"temperature": 68, "time": stamp()})

    upstream = web.Application()
    upstream.router.add_get("/measure", data)
    async with TestServer(upstream) as remote:
        local = Local(tmp_path / "state", zigbee_dir=tmp_path / "zigbee")
        await local.auth.setup({"enabled": False})
        local.installation.save(
            {
                "houses": [{"id": "h", "name": "Maison"}],
                "rooms": [{"id": "r", "name": "Salon", "house_id": "h"}],
                "assignments": [],
            }
        )
        async with TestClient(TestServer(create_local_app(local, background=False))) as client:
            body = config(
                "http",
                url=str(remote.make_url("/measure")),
                token="http-secret",
                rules=[
                    {
                        "id": "t",
                        "name": "Température",
                        "temperature": "temperature",
                        "unit": "F",
                        "timestamp": "time",
                    }
                ],
            )
            preview = await client.post("/api/v1/sensor-sources/test", json=body)
            assert preview.status == 200 and (await preview.json())["sensors"][0]["temperature"] == 20
            source = await (await client.post("/api/v1/sensor-sources", json=body)).json()
            assert "http-secret" not in json.dumps(source)
            identifier = source["id"]
            assert (await client.post(f"/api/v1/sensor-sources/{identifier}/discover", json={})).status == 200
            result = await (
                await client.put(
                    f"/api/v1/sensor-sources/{identifier}/imports", json={"ids": ["t"], "room_id": "r"}
                )
            ).json()
            sensor = result["ids"][0]
            assert local.installation.layout["assignments"] == [
                {"id": sensor, "kind": "sensor", "room_id": "r"}
            ]
            assert (
                await client.put(f"/api/v1/sensors/{sensor}/name", json={"name": "Local uniquement"})
            ).status == 200
            assert (await client.delete(f"/api/v1/sensors/{sensor}")).status == 200
            assert not local.installation.layout["assignments"]
            assert (await client.delete(f"/api/v1/sensor-sources/{identifier}")).status == 200
            records = "".join(p.read_text() for p in local.installation.directory.glob("history-*.jsonl"))
            assert "http-secret" not in records
        assert seen and set(seen) == {"GET"}


async def test_home_assistant_rest_websocket_and_normalization():
    commands = []

    async def states(request):
        assert request.headers["Authorization"] == "Bearer example-token"
        return web.json_response(
            [
                {
                    "entity_id": "sensor.temperature",
                    "state": "68",
                    "last_updated": stamp(),
                    "attributes": {"device_class": "temperature", "unit_of_measurement": "°F"},
                }
            ]
        )

    async def socket(request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_json({"type": "auth_required"})
        commands.append(await ws.receive_json())
        await ws.send_json({"type": "auth_ok"})
        commands.append(await ws.receive_json())
        await ws.send_json(
            {
                "type": "event",
                "event": {
                    "event_type": "state_changed",
                    "data": {
                        "new_state": {
                            "entity_id": "sensor.temperature",
                            "state": "21",
                            "last_updated": stamp(),
                            "attributes": {"device_class": "temperature", "unit_of_measurement": "°C"},
                        }
                    },
                },
            }
        )
        async for _ in ws:
            pass
        return ws

    app = web.Application()
    app.router.add_get("/api/states", states)
    app.router.add_get("/api/websocket", socket)
    async with TestServer(app) as server:
        driver = HTTPProvider(validate(config("home-assistant", url=str(server.make_url("")).rstrip("/"))))
        received = []
        updated = asyncio.Event()

        def emit(record):
            received.append(record)
            if record["temperature"] == 21:
                updated.set()

        task = asyncio.create_task(driver.run(emit, lambda _: None))
        try:
            async with asyncio.timeout(3):
                await updated.wait()
            assert received[0]["temperature"] == 20
            assert commands[0] == {"type": "auth", "access_token": "example-token"}
            assert commands[1] == {"id": 1, "type": "subscribe_events", "event_type": "state_changed"}
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


async def test_deconz_centidegrees_humidity_and_read_only_websocket():
    changed = asyncio.Event()
    requested = []
    value = {"temperature": 2012}

    async def sensor_data(request):
        requested.append(request.method)
        changed.set()
        return web.json_response(
            {
                "1": {
                    "type": "ZHATemperature",
                    "name": "Salon",
                    "uniqueid": "00:12:4b:00:00:00:00:01-01-0402",
                    "state": {**value, "lastupdated": stamp()},
                    "config": {"reachable": True, "battery": 75},
                },
                "2": {
                    "name": "Humidité",
                    "uniqueid": "00:12:4b:00:00:00:00:01-01-0405",
                    "state": {"humidity": 4567},
                },
            }
        )

    async def ws_handler(request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        value["temperature"] = 2150
        changed.clear()
        await ws.send_json({"t": "event", "r": "sensors", "e": "changed", "id": "1"})
        async for _ in ws:
            pytest.fail("deCONZ must never receive application commands")
        return ws

    async def settings(request):
        requested.append(request.method)
        return web.json_response({"websocketport": server.port})

    app = web.Application()
    app.router.add_get("/api/example-token/sensors", sensor_data)
    app.router.add_get("/api/example-token/config", settings)
    app.router.add_get("/", ws_handler)
    async with TestServer(app) as server:
        driver = HTTPProvider(validate(config("deconz", url=str(server.make_url("")).rstrip("/"))))
        received = []
        ready = asyncio.Event()

        def emit(record):
            received.append(record)
            if record["temperature"] == 21.5:
                ready.set()

        task = asyncio.create_task(driver.run(emit, lambda _: None))
        try:
            async with asyncio.timeout(3):
                await ready.wait()
            assert received[0]["temperature"] == 20.12
            assert received[0]["humidity"] == 45.67
            assert received[0]["battery"] == 75
            assert set(requested) == {"GET"}
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


async def test_dedicated_disable_preserves_network_and_external_is_not_switchable(tmp_path):
    manager = SensorManager(tmp_path)
    manager.bridge = AsyncMock()
    network = tmp_path / "network.json"
    network.write_text('{"channelList":[20]}')
    await manager.set_dedicated(False)
    assert network.read_text() == '{"channelList":[20]}'
    assert not SensorManager(tmp_path).dedicated_enabled
    source = (await manager.save_source(config()))["id"]
    manager.receive(source, sample("x", "T", 20, fallback=True))
    manager.import_sensors(source, ["x"])
    with pytest.raises(APIError):
        await manager.switch(manager.list()[0]["id"], "OFF")
    manager.bridge.command.assert_not_called()


@pytest.mark.parametrize("connector", ["mqtt", "zigbee2mqtt"])
async def test_real_mqtt_subscription_reconnect_surface_without_publish(tmp_path, connector):
    commands = []
    writers = []

    async def handle(reader, writer):
        writers.append(writer)
        try:
            while True:
                header = (await reader.readexactly(1))[0]
                length, multiplier = 0, 1
                while True:
                    digit = (await reader.readexactly(1))[0]
                    length += (digit & 127) * multiplier
                    if not digit & 128:
                        break
                    multiplier *= 128
                data = await reader.readexactly(length)
                command = header >> 4
                commands.append(command)
                if command == 1:
                    writer.write(b"\x20\x02\x00\x00")
                elif command == 8:
                    writer.write(b"\x90\x03" + data[:2] + b"\x00")
                    frames = (
                        [("home/salon", {"temperature": 21})]
                        if connector == "mqtt"
                        else [
                            ("zigbee2mqtt/bridge/state", {"state": "online"}),
                            (
                                "zigbee2mqtt/bridge/devices",
                                [
                                    {
                                        "type": "EndDevice",
                                        "ieee_address": IEEE,
                                        "friendly_name": "salon",
                                        "definition": {"exposes": [{"property": "temperature"}]},
                                    }
                                ],
                            ),
                            ("zigbee2mqtt/salon", {"temperature": 21, "last_seen": stamp()}),
                        ]
                    )
                    for topic, payload in frames:
                        topic = topic.encode()
                        packet = len(topic).to_bytes(2, "big") + topic + json.dumps(payload).encode()
                        remaining, size = bytearray(), len(packet)
                        while True:
                            digit = size % 128
                            size //= 128
                            remaining.append(digit | (128 if size else 0))
                            if not size:
                                break
                        writer.write((b"\x30" if connector == "mqtt" else b"\x31") + remaining + packet)
                elif command == 12:
                    writer.write(b"\xd0\x00")
                elif command == 14:
                    break
                else:
                    raise AssertionError("Unexpected MQTT write")
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()
            await writer.wait_closed()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    driver = MQTTProvider(validate(config(connector, port=port)))
    record = asyncio.Future()

    def emit(value):
        if not record.done() and value["temperature"] is not None:
            record.set_result(value)

    task = asyncio.create_task(driver.run(emit, lambda _: None))
    try:
        async with asyncio.timeout(4):
            received = await record
        assert received["temperature"] == 21 and received["last_seen"]
        assert 3 not in commands  # No MQTT PUBLISH to the user's broker.
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        for writer in writers:
            writer.close()
        server.close()
        await server.wait_closed()


async def test_external_sensor_disconnect_triggers_existing_heating_safety(tmp_path):
    from chauffassistant.repositories.installation import Installation
    from chauffassistant.services.heating import Heating, defaults

    manager = SensorManager(tmp_path / "sensors")
    source = (await manager.save_source(config()))["id"]
    manager.receive(source, sample("t", "Salon", 19, fallback=True))
    sensor = manager.import_sensors(source, ["t"])[0]
    manager.connection(source, False)
    installation = Installation(tmp_path / "installation")
    installation.save(
        {
            "houses": [{"id": "h", "name": "Maison"}],
            "rooms": [{"id": "r", "name": "Salon", "house_id": "h"}],
            "assignments": [
                {"id": sensor, "kind": "sensor", "room_id": "r"},
                {"id": "m", "kind": "miner", "room_id": "r"},
            ],
        }
    )
    devices = AsyncMock()
    devices.list.return_value = [
        {
            "id": "m",
            "name": "Mineur",
            "online": True,
            "status": {"power_watts": 300, "power_available": True},
            "capabilities": {
                "start_stop": True,
                "set_power_target": True,
                "min_power_watts": 200,
                "max_power_watts": 1000,
            },
        }
    ]
    weather = AsyncMock()
    weather.fetch.return_value = {"temperature": None, "source": "Sans météo"}
    engine = Heating(tmp_path / "heating", installation, devices, manager, weather)
    engine.config = defaults() | {
        "enabled": True,
        "mode": "control",
        "buildings": {"h": {"kind": "house", "insulation": "average", "weather": False}},
        "rooms": {
            "r": {
                "area": 20,
                "height": 2.5,
                "inertia": 12,
                "other_heating": "none",
                "other_known": True,
                "other_watts": 0,
            }
        },
        "zones": [
            {
                "id": "z",
                "name": "Salon",
                "house_id": "h",
                "room_ids": ["r"],
                "master_id": sensor,
                "enabled": True,
                "target": None,
                "schedule": [],
            }
        ],
    }
    await engine.tick()
    assert engine.states[0]["state"] == "safe"
    devices.command.assert_awaited_with("m", "mining", {"mode": "stop"}, automated=True)


async def test_reconnect_and_cancellation_do_not_leak_credentials_or_tasks(tmp_path, monkeypatch):
    from chauffassistant.services import sensor_sources

    manager = SensorManager(tmp_path)
    await manager.set_dedicated(False)
    source = (await manager.save_source(config(password="DO-NOT-LOG")))["id"]
    calls = []
    recovered = asyncio.Event()

    class FakeProvider:
        async def run(self, emit, connected):
            calls.append(True)
            if len(calls) == 1:
                raise RuntimeError("DO-NOT-LOG")
            connected(True)
            emit(sample("t", "Salon", 20, fallback=True))
            recovered.set()
            await asyncio.Event().wait()

    monkeypatch.setattr(sensor_sources, "provider", lambda _: FakeProvider())
    task = asyncio.create_task(manager.run())
    try:
        async with asyncio.timeout(4):
            await recovered.wait()
        assert len(calls) == 2 and manager.connections[source]
        assert "DO-NOT-LOG" not in json.dumps(manager.source_status())
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    assert not manager.jobs and not manager.connections[source]


async def test_generic_http_redirects_and_oversized_responses_are_rejected():
    calls = []

    async def redirect(request):
        raise web.HTTPFound("/destination")

    async def destination(request):
        calls.append(True)
        return web.json_response({"temperature": 20})

    async def oversized(request):
        return web.Response(body=b" " * (1024 * 1024 + 1))

    app = web.Application()
    app.router.add_get("/redirect", redirect)
    app.router.add_get("/destination", destination)
    app.router.add_get("/oversized", oversized)
    async with TestServer(app) as server:
        import aiohttp

        async with aiohttp.ClientSession() as session:
            for endpoint in ("/redirect", "/oversized"):
                driver = HTTPProvider(validate(config("http", url=str(server.make_url(endpoint)))))
                with pytest.raises(APIError):
                    await driver.snapshot(session)
    assert not calls


async def test_secret_replacement_clears_empty_fields_and_readings_keep_receipt_time(tmp_path):
    manager = SensorManager(tmp_path)
    identifier = (await manager.save_source(config("http", token="old-token")))["id"]
    await manager.save_source({"token": "new-token", "clear_credentials": True}, identifier)
    assert manager.sources[identifier]["token"] == "new-token"
    assert "new-token" not in json.dumps(manager.source_status())
    driver = MQTTProvider(validate(config()))
    records = []
    received = stamp(now() - timedelta(minutes=20))
    driver.message("home/salon", b'{"temperature":20}', False, records.append, lambda _: None, received)
    assert records[0]["last_seen"] == received
