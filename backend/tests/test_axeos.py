import asyncio
import json

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from chauffassistant.drivers.axeos import AxeOS
from chauffassistant.models.errors import APIError
from chauffassistant.services.devices import Devices


def info(**patch):
    return {
        "ASICModel": "BM1370",
        "boardVersion": "601",
        "version": "v2.15.4",
        "hashRate": 1200,
        "temp": 52,
        "power": 18,
        "fanrpm": 5000,
        "fanspeed": 60,
        "autofanspeed": 1,
        "miningPaused": False,
        "overheat_mode": 0,
        **patch,
    }


async def test_axeos_rest_units_commands_and_fault_guard():
    data = info()
    calls = []

    async def read(request):
        # ESP-Miner can deliver system info in several HTTP chunks.
        response = web.StreamResponse(headers={"Content-Type": "application/json"})
        await response.prepare(request)
        raw = json.dumps(data).encode()
        await response.write(raw[:30])
        await asyncio.sleep(0.01)
        await response.write(raw[30:])
        return response

    async def command(request):
        calls.append((request.method, request.path, await request.json() if request.can_read_body else None))
        return web.Response(text="OK")

    app = web.Application()
    app.router.add_get("/api/system/info", read)
    app.router.add_post("/api/system/pause", command)
    app.router.add_post("/api/system/resume", command)
    app.router.add_patch("/api/system", command)
    async with TestServer(app) as server:
        driver = AxeOS(f"{server.host}:{server.port}", data)
        status = await driver.status()
        assert status["hashrate_ths"] == 1.2 and status["power_watts"] == 18
        assert status["temperature"] == 52 and status["can_start"]
        await driver.command("mining", {"mode": "stop"})
        await driver.command("mining", {"mode": "start"})
        await driver.command("fan", {"mode": "auto"})
        assert calls == [
            ("POST", "/api/system/pause", None),
            ("POST", "/api/system/resume", None),
            ("PATCH", "/api/system", {"autofanspeed": 1}),
        ]
        data["overheat_mode"] = 1
        with pytest.raises(APIError, match="bloqué"):
            await driver.command("mining", {"mode": "start"})
        assert len(calls) == 3
        with pytest.raises(APIError):
            await driver.command("power-target", {"watts": 40})
        with pytest.raises(APIError):
            await driver.command("fan", {"mode": "manual", "percent": 0})
        data["overheat_mode"] = 0
        data["fanrpm"] = 0
        assert not (await driver.status())["can_start"]


async def test_axeos_discovery_does_not_wait_for_tcp_timeout(tmp_path, monkeypatch):
    cancelled = asyncio.Event()

    async def slow_tcp(self, host):
        try:
            await asyncio.sleep(120)
        finally:
            cancelled.set()

    async def request(*args, **kwargs):
        return info()

    monkeypatch.setattr(Devices, "_tcp_identity", slow_tcp)
    monkeypatch.setattr(AxeOS, "request", request)
    devices = Devices(tmp_path)
    async with asyncio.timeout(1):
        device = await devices.probe("192.168.1.190")
    assert device["driver"] == "axeos" and device["model"] == "Bitaxe BM1370"
    assert cancelled.is_set()
    status = (await devices.list())[0]
    assert status["online"] and status["status"]["hashrate_ths"] == 1.2


@pytest.mark.parametrize("invalid", [{}, {"ASICModel": "Unknown"}, {"hashRate": float("nan")}])
def test_axeos_rejects_unrecognized_or_invalid_responses(invalid):
    with pytest.raises(APIError):
        AxeOS.validate(invalid if not invalid else info(**invalid))
