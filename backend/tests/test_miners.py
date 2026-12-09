import asyncio
import json
import os
import struct
from types import SimpleNamespace

import asyncssh
import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from chauffassistant.drivers.miners import Braiins, HostVerifier, exchange
from chauffassistant.models.errors import APIError


async def test_tcp_reader_accepts_complete_json_without_waiting_for_eof():
    async def peer(reader, writer):
        await reader.read(1024)
        writer.write(
            json.dumps({"STATUS": [{"STATUS": "S"}], "SUMMARY": [{"MHS 5s": 0, "MHS av": 5000000}]}).encode()
            + b"\0"
        )
        await writer.drain()
        await asyncio.sleep(0.2)
        writer.close()
        await writer.wait_closed()

    server = await asyncio.start_server(peer, "127.0.0.1", 0)
    async with server:
        result = await exchange(
            "127.0.0.1", "summary", json_mode=True, port=server.sockets[0].getsockname()[1]
        )
        assert result["SUMMARY"][0]["MHS 5s"] == 0


def test_ssh_first_key_is_pinned_and_key_changes_rejected(tmp_path):
    path = tmp_path / "known_hosts"
    verifier = HostVerifier(path)
    first = asyncssh.generate_private_key("ssh-ed25519").convert_to_public()
    second = asyncssh.generate_private_key("ssh-ed25519").convert_to_public()
    assert verifier.validate_host_public_key("192.168.1.5", "192.168.1.5", 22, first)
    assert verifier.validate_host_public_key("192.168.1.5", "192.168.1.5", 22, first)
    assert not verifier.validate_host_public_key("192.168.1.5", "192.168.1.5", 22, second)
    if os.name != "nt":
        assert path.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("identifier", ["../x", "x;reboot", "chauff-internal", "UPPER", "a" * 41, ""])
def test_preset_ids_do_not_allow_paths_or_shell(identifier):
    with pytest.raises(APIError):
        Braiins.preset_id(identifier)


def test_preset_never_relaxes_live_thermal_protections():
    current = {
        "format": {"model": "S9"},
        "temp_control": {"hot_temp": 90, "dangerous_temp": 100},
        "fan_control": {},
    }
    valid = {
        "format": {"model": "S9"},
        "temp_control": {"mode": "manual", "hot_temp": 85, "dangerous_temp": 95},
        "fan_control": {"speed": 60},
    }
    Braiins.validate_preset(valid, current)
    with pytest.raises(APIError):
        Braiins.validate_preset(valid | {"temp_control": valid["temp_control"] | {"hot_temp": 95}}, current)
    with pytest.raises(APIError):
        Braiins.validate_preset(valid | {"fan_control": {"speed": 0}}, current)
    with pytest.raises(APIError):
        Braiins.validate_preset(valid | {"format": {"model": "S19"}}, current)


async def test_braiins_telemetry_prefers_short_window_zero_and_marks_power_estimated():
    driver = Braiins("127.0.0.1", "S9", "22.08.1-plus")
    frames = {
        "summary": {"SUMMARY": [{"MHS 5s": 0, "MHS av": 5e6}]},
        "temps": {"TEMPS": [{"Chip": 64}]},
        "fans": {"FANS": [{"Speed": 55}]},
        "tunerstatus": {
            "TUNERSTATUS": [
                {
                    "ApproximateMinerPowerConsumption": 300,
                    "PowerLimit": 350,
                    "TunerChainStatus": [{"Status": "Stable"}],
                }
            ]
        },
        "tempctrl": {"TEMPCTRL": [{"Mode": "Automatic"}]},
    }

    async def query(command, optional=False):
        return frames[command]

    driver.query = query
    result = await driver.status()
    assert result["hashrate_available"] and result["hashrate_ths"] == 0
    assert result["power_estimated"] and result["power_watts"] == 300
    assert result["temperature"] == 64 and result["fan_mode"] == "auto"


@pytest.mark.parametrize("initial_time", [0, 30, 100])
async def test_power_target_requires_cooling_and_live_firmware_limits(monkeypatch, initial_time):
    clock = [initial_time]
    monkeypatch.setattr("chauffassistant.drivers.miners.time", SimpleNamespace(monotonic=lambda: clock[0]))
    driver = Braiins("127.0.0.1", "S9", "22.08.1-plus")
    driver.authenticated = True
    driver.minimum = 200
    driver.maximum = 1000
    config = {
        "fanControl": {"speed": 60, "immersionModeEnabled": False},
        "tempControl": {"mode": "MANUAL"},
        "autotuning": {"enabled": True, "mode": "POWER_TARGET", "powerTarget": 300},
    }
    calls = []

    async def read_config():
        return config, {}

    async def graph(query, variables=None):
        calls.append(variables)
        return {"bosminer": {"config": {"updateAutotuning": {"__typename": "AutotuningOut"}}}}

    driver.config, driver.graph = read_config, graph
    with pytest.raises(APIError):
        await driver.command("power-target", {"watts": 1001})
    assert not calls
    config["fanControl"]["speed"] = 0
    with pytest.raises(APIError):
        await driver.command("power-target", {"watts": 400})
    assert not calls
    config["fanControl"]["speed"] = 60
    await driver.command("power-target", {"watts": 400})
    assert calls == [{"input": {"mode": "POWER_TARGET", "powerTarget": 400}}]
    with pytest.raises(APIError, match="60 secondes"):
        await driver.command("power-target", {"watts": 500})
    clock[0] += 59
    with pytest.raises(APIError, match="60 secondes"):
        await driver.command("power-target", {"watts": 500})
    assert len(calls) == 1
    clock[0] += 1
    await driver.command("power-target", {"watts": 500})
    assert calls[-1] == {"input": {"mode": "POWER_TARGET", "powerTarget": 500}}


@pytest.mark.parametrize("grpc_status", ["0", "7", None])
async def test_modern_pause_requires_successful_grpc_trailer(grpc_status):
    from aiohttp import ClientSession

    async def pause(request):
        assert request.path.endswith("/PauseMining") and await request.read() == b"\0" * 5
        trailer = ("grpc-status: " + grpc_status + "\r\n").encode() if grpc_status is not None else b""
        raw = b"\x80" + struct.pack("!I", len(trailer)) + trailer if trailer else b""
        return web.Response(body=raw, content_type="application/grpc-web+proto")

    app = web.Application()
    app.router.add_post("/braiins.boser.web.ActionsService/PauseMining", pause)
    async with TestServer(app) as server, ClientSession() as session:
        driver = Braiins(server.host + ":" + str(server.port), "S19", "26.08-plus")
        driver.authenticated = True
        driver.http = session
        if grpc_status == "0":
            await driver.command("mining", {"mode": "stop"})
        else:
            with pytest.raises(APIError):
                await driver.command("mining", {"mode": "stop"})


@pytest.mark.parametrize("firmware", ["26.08-plus", "26.10-plus", "2026-10-19-0-46be68fe-26.10-plus"])
def test_modern_verified_braiins_versions_enable_control(firmware):
    driver = Braiins("127.0.0.1", "S19j Pro", firmware)
    assert driver.controlled and driver.modern
    assert driver.capabilities()["authenticate"]
    assert not driver.capabilities()["set_power_target"]  # Authentication still required.


def test_unknown_braiins_version_stays_read_only():
    driver = Braiins("127.0.0.1", "S19", "99.00-plus")
    assert not driver.controlled and not driver.capabilities()["authenticate"]


@pytest.mark.parametrize(
    ("stats_rate", "short_rate", "expected"),
    [("3129.79", "4000000", 3.12979), ("0", "4000000", 0), ("NaN", "4000000", 4), ("", "", None)],
)
async def test_avalon_realtime_hashrate_ignores_average(monkeypatch, stats_rate, short_rate, expected):
    from chauffassistant.drivers import miners

    async def exchange_stub(host, command):
        if command == "summary":
            return f"STATUS=S,|SUMMARY=0,MHS av=6000000,MHS 5s={short_rate}|"
        return f"STATUS=S,|TAvg[55] GHSspd[{stats_rate}] GHSavg[6000]|"

    monkeypatch.setattr(miners, "exchange", exchange_stub)
    status = await miners.Avalon("127.0.0.1").status()
    assert status["hashrate_available"] is (expected is not None)
    assert status["hashrate_ths"] == pytest.approx(expected or 0)


@pytest.mark.parametrize("running", [True, False])
async def test_edit_active_preset_only_restarts_bosminer_while_running(running):
    import hashlib
    from unittest.mock import AsyncMock, Mock

    driver = Braiins("127.0.0.1", "S9", "22.08.1-plus")
    driver.active_preset = "eco"
    raw = b"[fan_control]\nspeed = 50\n"
    driver.current = AsyncMock(return_value=({"fan_control": {"speed": 50}}, raw))
    driver.editor = AsyncMock(return_value={"revision": hashlib.sha256(raw).hexdigest(), "boards": []})
    driver.status = AsyncMock(return_value={"operating_state": "running" if running else "idle"})
    driver.resolve_preset = AsyncMock(side_effect=lambda document: document)
    driver.validate_preset = Mock()
    driver.remote = AsyncMock(side_effect=lambda command, data=None: raw if command.startswith("cat ") else b"")
    driver.minimum, driver.maximum = 100, 1000

    await driver.save_editor({
        "id": "eco",
        "revision": hashlib.sha256(raw).hexdigest(),
        "fan_percent": 60,
        "tuner_enabled": True,
        "power_target": 300,
    })
    command, payload = driver.remote.await_args.args
    assert b"speed = 60" in payload
    assert "mv /etc/bosminer.toml.chauff-editor /etc/bosminer.toml.eco" in command
    assert ("restart" in command) is running
    assert driver.active_preset == ("eco" if running else "")
