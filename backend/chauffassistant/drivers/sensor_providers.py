"""Read-only sensor adapters. No heating decisions and no gateway writes."""

import asyncio
import json
import ssl
import threading
from contextlib import suppress
from typing import Callable, Protocol
from urllib.parse import quote, urlsplit, urlunsplit

import aiohttp
import paho.mqtt.client as mqtt
from paho.mqtt.client import topic_matches_sub

from chauffassistant.models.errors import APIError, require
from chauffassistant.models.protocol import stamp
from chauffassistant.models.sensor_sources import MAX_BYTES, MAX_DEVICES, mapped, physical_id, sample
from chauffassistant.models.validation import finite


class SensorProvider(Protocol):
    async def run(self, emit: Callable[[dict], None], connected: Callable[[bool], None]) -> None:
        """Emit normalized readings and connection changes until cancelled."""
        ...


class HTTPProvider:
    def __init__(self, config):
        self.config = config
        self.changed = asyncio.Event()
        self.websocket_port = None

    async def get(self, client, url):
        auth = None
        headers = {"Accept": "application/json"}
        if (
            self.config["connector"] == "home-assistant"
            or self.config["connector"] == "http"
            and self.config.get("token")
        ):
            headers["Authorization"] = "Bearer " + self.config["token"]
        elif self.config["connector"] == "http" and self.config.get("username"):
            auth = aiohttp.BasicAuth(self.config["username"], self.config.get("password", ""))
        async with client.get(url, headers=headers, auth=auth, allow_redirects=False) as response:
            require(response.status == 200, f"Passerelle : HTTP {response.status}", 502)
            raw = bytearray()
            async for chunk in response.content.iter_chunked(65536):
                raw.extend(chunk)
                require(len(raw) <= MAX_BYTES, "Réponse de passerelle trop volumineuse", 502)
            try:
                return json.loads(raw)
            except (ValueError, UnicodeError):
                require(False, "Réponse JSON invalide", 502)

    async def snapshot(self, client):
        c = self.config
        if c["connector"] == "http":
            payload = await self.get(client, c["url"])
            return [mapped(rule, payload) for rule in c["rules"]]
        if c["connector"] == "home-assistant":
            states = await self.get(client, c["url"] + "/api/states")
            require(
                isinstance(states, list) and len(states) <= 10000, "Inventaire Home Assistant invalide", 502
            )
            return [item for state in states if (item := self.ha_state(state)) is not None][:MAX_DEVICES]
        key = quote(c["token"], safe="")
        payload = await self.get(client, c["url"] + f"/api/{key}/sensors")
        require(isinstance(payload, dict) and len(payload) <= 1024, "Inventaire deCONZ invalide", 502)
        if self.websocket_port is None:
            try:
                config = await self.get(client, c["url"] + f"/api/{key}/config")
                port = config.get("websocketport")
                if type(port) is int and 1 <= port <= 65535:
                    self.websocket_port = port
            except Exception:
                pass  # Polling remains available if websocket config isn't exposed.
        grouped, temperature_groups, temperature_counts = {}, set(), {}
        for device in payload.values():
            if isinstance(device, dict) and (
                "temperature" in device.get("state", {}) or "Temperature" in device.get("type", "")
            ):
                physical = physical_id(device.get("uniqueid", ""))
                if physical:
                    temperature_counts[physical] = temperature_counts.get(physical, 0) + 1
        for identifier, device in payload.items():
            if not isinstance(device, dict):
                continue
            state, config = device.get("state", {}), device.get("config", {})
            physical = physical_id(device.get("uniqueid", ""))
            if temperature_counts.get(physical, 0) > 1:
                # Multiple temperature endpoints on one radio must remain distinct.
                identifier = "-".join(device.get("uniqueid", identifier).split("-")[:2])
                physical = ""
            else:
                identifier = physical or identifier
            previous = grouped.get(identifier)
            if "temperature" in state or "Temperature" in device.get("type", ""):
                temperature_groups.add(identifier)
                record = sample(
                    identifier,
                    device.get("name", identifier),
                    state["temperature"] / 100
                    if finite(state.get("temperature"))
                    else state.get("temperature"),
                    timestamp=state.get("lastupdated"),
                    available=config.get("reachable", True),
                    physical=physical,
                    battery=config.get("battery"),
                    model=device.get("modelid", ""),
                    manufacturer=device.get("manufacturername", ""),
                )
                if previous and previous.get("humidity") is not None:
                    record["humidity"] = previous["humidity"]
                grouped[identifier] = record
            if finite(state.get("humidity")):
                record = grouped.setdefault(identifier, sample(identifier, device.get("name", identifier)))
                record["humidity"] = state["humidity"] / 100 if 0 <= state["humidity"] <= 10000 else None
        return [record for key, record in grouped.items() if key in temperature_groups][:MAX_DEVICES]

    @staticmethod
    def ha_state(state):
        if not isinstance(state, dict):
            return None
        attributes = state.get("attributes") or {}
        identifier = state.get("entity_id", "")
        if not identifier.startswith("sensor.") or attributes.get("device_class") != "temperature":
            return None
        return sample(
            identifier,
            attributes.get("friendly_name", identifier),
            state.get("state"),
            unit=attributes.get("unit_of_measurement", "C"),
            timestamp=state.get("last_reported") or state.get("last_updated"),
            available=state.get("state") not in {"unavailable", "unknown"},
            humidity=attributes.get("humidity"),
            battery=attributes.get("battery_level"),
            physical=attributes.get("ieee_address", ""),
        )

    async def websocket(self, client, emit):
        c = self.config
        while True:
            try:
                if c["connector"] == "deconz" and not self.websocket_port:
                    await asyncio.sleep(5)
                    continue
                u = urlsplit(c["url"])
                if c["connector"] == "home-assistant":
                    url = urlunsplit(
                        ("wss" if u.scheme == "https" else "ws", u.netloc, "/api/websocket", "", "")
                    )
                else:
                    host = f"[{u.hostname}]" if ":" in u.hostname else u.hostname
                    url = f"{'wss' if u.scheme == 'https' else 'ws'}://{host}:{self.websocket_port}"
                async with client.ws_connect(url, heartbeat=30, max_msg_size=MAX_BYTES) as ws:
                    if c["connector"] == "home-assistant":
                        require(
                            (await ws.receive_json())["type"] == "auth_required", "WebSocket HA invalide", 502
                        )
                        await ws.send_json({"type": "auth", "access_token": c["token"]})
                        require((await ws.receive_json())["type"] == "auth_ok", "Token HA refusé", 502)
                        await ws.send_json(
                            {"id": 1, "type": "subscribe_events", "event_type": "state_changed"}
                        )
                    async for message in ws:
                        if message.type != aiohttp.WSMsgType.TEXT:
                            continue
                        try:
                            data = json.loads(message.data)
                        except ValueError:
                            continue
                        if c["connector"] == "home-assistant":
                            event = data.get("event", {})
                            state = event.get("data", {}).get("new_state")
                            if event.get("event_type") == "state_changed" and (
                                record := self.ha_state(state)
                            ):
                                emit(record)
                        elif data.get("r") == "sensors":
                            # Re-read the complete read-only resource after partial WS events.
                            self.changed.set()
            except asyncio.CancelledError:
                raise
            except Exception:
                pass  # REST polling is the fallback; never change remote configuration.
            await asyncio.sleep(5)

    async def run(self, emit, connected):
        timeout = aiohttp.ClientTimeout(total=10, sock_read=10)
        async with aiohttp.ClientSession(timeout=timeout, trust_env=False) as client:
            watcher = None
            previous = {}
            try:
                while True:
                    records = await self.snapshot(client)
                    connected(True)
                    current = {record["external_id"]: record for record in records}
                    for key, old in previous.items():
                        if key not in current:
                            emit(old | {"available": False, "last_seen": ""})
                    previous = current
                    for record in records:
                        emit(record)
                    if watcher is None and self.config["connector"] != "http":
                        watcher = asyncio.create_task(self.websocket(client, emit))
                    self.changed.clear()
                    try:
                        async with asyncio.timeout(self.config["interval"]):
                            await self.changed.wait()
                        await asyncio.sleep(0.5)  # Coalesce event bursts.
                    except TimeoutError:
                        pass
            finally:
                if watcher:
                    watcher.cancel()
                    await asyncio.gather(watcher, return_exceptions=True)


class MQTTProvider:
    def __init__(self, config):
        self.config = config
        self.devices, self.names, self.pending = {}, {}, {}
        self.bridge_online = False
        self.availability = {}

    @staticmethod
    def payload(raw, limit=65536):
        if not isinstance(raw, (bytes, bytearray, str)) or len(raw) > limit:
            return None
        try:
            return json.loads(raw)
        except (ValueError, UnicodeError):
            try:
                return raw.decode() if isinstance(raw, (bytes, bytearray)) else raw
            except UnicodeError:
                return None

    def message(self, topic, raw, retained, emit, connected, received_at=None):
        payload = self.payload(raw, MAX_BYTES if topic.endswith("/bridge/devices") else 65536)
        if payload is None:
            return
        c = self.config
        if c["connector"] == "mqtt":
            for rule in c["rules"]:
                if topic_matches_sub(rule["topic"], topic):
                    identifier = (
                        rule["id"] + ":" + topic if any(x in rule["topic"] for x in "+#") else rule["id"]
                    )
                    record = mapped(rule, payload, identifier, retained=retained)
                    if record["last_seen"] and not rule.get("timestamp") and received_at:
                        record["last_seen"] = received_at
                    emit(record)
            return
        prefix = c["base_topic"] + "/"
        if not topic.startswith(prefix):
            return
        name = topic[len(prefix) :]
        if name == "bridge/state":
            state = payload.get("state") if isinstance(payload, dict) else payload
            self.bridge_online = state == "online"
            connected(self.bridge_online)
        elif name == "bridge/devices" and isinstance(payload, list):
            previous = self.devices
            self.devices, self.names = {}, {}
            for device in payload[: MAX_DEVICES * 4]:
                if not isinstance(device, dict) or device.get("type") == "Coordinator":
                    continue
                definition = device.get("definition") or {}
                exposes = definition.get("exposes") or []

                def has_temperature(items):
                    return any(
                        item.get("property") == "temperature" or has_temperature(item.get("features", []))
                        for item in items
                        if isinstance(item, dict)
                    )

                ieee = physical_id(device.get("ieee_address"))
                friendly = device.get("friendly_name")
                if not ieee or not isinstance(friendly, str) or not has_temperature(exposes):
                    continue
                self.names[friendly] = ieee
                record = previous.get(ieee) or sample(
                    ieee,
                    friendly,
                    physical=ieee,
                    model=definition.get("model", ""),
                    manufacturer=definition.get("vendor", ""),
                )
                record["name"] = friendly
                self.devices[ieee] = record
                emit(record)
                for pending_name in (friendly, friendly + "/availability"):
                    if pending_name in self.pending:
                        old_payload, old_retained, old_received = self.pending.pop(pending_name)
                        self.message(
                            prefix + pending_name, old_payload, old_retained, emit, connected, old_received
                        )
                if len(self.devices) >= MAX_DEVICES:
                    break
            for identifier, old in previous.items():
                if identifier not in self.devices:
                    emit(old | {"available": False, "last_seen": ""})
            self.availability = {
                key: value for key, value in self.availability.items() if key in self.devices
            }
        elif not name.startswith("bridge/"):
            availability = name.endswith("/availability")
            ieee = self.names.get(name.removesuffix("/availability"))
            if ieee:
                old = self.devices[ieee]
                if availability:
                    state = payload.get("state") if isinstance(payload, dict) else payload
                    self.availability[ieee] = state == "online"
                    old["available"] = state == "online"
                    emit(old)
                elif isinstance(payload, dict):
                    record = sample(
                        ieee,
                        old["name"],
                        payload.get("temperature"),
                        humidity=payload.get("humidity"),
                        battery=payload.get("battery"),
                        timestamp=payload.get("last_seen"),
                        fallback=not retained,
                        available=self.availability.get(ieee, True),
                        physical=ieee,
                        model=old["model"],
                        manufacturer=old["manufacturer"],
                    )
                    if record["last_seen"] and not payload.get("last_seen") and received_at:
                        record["last_seen"] = received_at
                    if "temperature" in payload:
                        self.devices[ieee] = record
                        emit(record)
            elif len(self.pending) < MAX_DEVICES and len(raw) <= 4096:
                self.pending[name] = (raw, retained, received_at)

    async def run(self, emit, connected):
        # Paho owns its network thread. Keep asyncio's Proactor on Windows so
        # the dedicated USB subprocess can run alongside MQTT subscriptions.
        c = self.config
        loop = asyncio.get_running_loop()
        ready, ended = loop.create_future(), loop.create_future()
        messages = asyncio.Queue(maxsize=128)
        capacity = threading.BoundedSemaphore(128)
        stopping = threading.Event()
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, reconnect_on_failure=False)
        client.connect_timeout = 5.0
        if c.get("username"):
            client.username_pw_set(c["username"], c.get("password", ""))
        if c["tls"]:
            client.tls_set_context(ssl.create_default_context())
        topics = (
            [c["base_topic"] + "/#"]
            if c["connector"] == "zigbee2mqtt"
            else list({r["topic"] for r in c["rules"]})
        )

        def finish(message):
            def signal():
                if not ended.done() and not stopping.is_set():
                    ended.set_result(message)

            loop.call_soon_threadsafe(signal)

        def on_connect(connection, userdata, flags, reason, properties):
            if reason.is_failure:
                finish("Connexion MQTT refusée")
                return
            code, _ = connection.subscribe([(topic, 0) for topic in topics])
            if code != mqtt.MQTT_ERR_SUCCESS:
                finish("Souscription MQTT refusée")

        def on_subscribe(connection, userdata, mid, reasons, properties):
            if any(reason.is_failure for reason in reasons):
                finish("Souscription MQTT refusée")
            else:

                def signal():
                    if not ready.done() and not stopping.is_set():
                        ready.set_result(True)

                loop.call_soon_threadsafe(signal)

        def on_message(connection, userdata, message):
            if stopping.is_set() or len(message.payload) > MAX_BYTES or not capacity.acquire(blocking=False):
                return

            received_at = stamp()

            def enqueue():
                if stopping.is_set():
                    capacity.release()
                else:
                    messages.put_nowait((message, received_at))

            try:
                loop.call_soon_threadsafe(enqueue)
            except RuntimeError:
                capacity.release()

        client.on_connect = on_connect
        client.on_subscribe = on_subscribe
        client.on_message = on_message
        client.on_connect_fail = lambda *_: finish("Broker MQTT inaccessible")
        client.on_disconnect = lambda *_: finish("Connexion au broker MQTT interrompue")
        waiting = None
        started = False
        try:
            client.connect_async(c["host"], c["port"], keepalive=30)
            require(client.loop_start() == mqtt.MQTT_ERR_SUCCESS, "Client MQTT indisponible", 503)
            started = True
            done, _ = await asyncio.wait({ready, ended}, timeout=10, return_when=asyncio.FIRST_COMPLETED)
            if ended in done:
                raise APIError(503, ended.result())
            require(ready in done, "Connexion MQTT expirée", 503)
            connected(c["connector"] != "zigbee2mqtt")
            while True:
                waiting = asyncio.create_task(messages.get())
                done, _ = await asyncio.wait({waiting, ended}, return_when=asyncio.FIRST_COMPLETED)
                if ended in done:
                    raise APIError(503, ended.result())
                message, received_at = waiting.result()
                capacity.release()
                waiting = None
                with suppress(ValueError, TypeError, RecursionError, KeyError):
                    self.message(message.topic, message.payload, message.retain, emit, connected, received_at)
        finally:
            stopping.set()
            if waiting:
                waiting.cancel()
                await asyncio.gather(waiting, return_exceptions=True)
            client.disconnect()
            if started:
                await asyncio.to_thread(client.loop_stop)


PROVIDERS = {
    "mqtt": MQTTProvider,
    "zigbee2mqtt": MQTTProvider,
    "home-assistant": HTTPProvider,
    "deconz": HTTPProvider,
    "http": HTTPProvider,
}


def provider(config) -> SensorProvider:
    return PROVIDERS[config["connector"]](config)
