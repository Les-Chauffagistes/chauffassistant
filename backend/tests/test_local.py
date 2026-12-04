import pytest
from aiohttp.test_utils import TestClient, TestServer
from chauffassistant.init import create_local_app
from chauffassistant.services.local import Local


@pytest.fixture
async def local(tmp_path):
    service = Local(tmp_path / "state", zigbee_dir=tmp_path / "zigbee")
    await service.auth.setup({"enabled": False})
    async with TestClient(TestServer(create_local_app(service, background=False))) as client:
        yield service, client


async def test_local_layout_pools_and_cloud_match_existing_api(local):
    service, client = local
    assert (await (await client.get("/api/v1/health")).json())["mode"] == "local"
    assert await (await client.get("/api/v1/devices")).json() == []
    layout = {"houses": [{"id": "h", "name": "Maison"}], "rooms": [], "assignments": []}
    response = await client.put("/api/v1/installation", json=layout)
    assert response.status == 200 and await response.json() == layout
    assert (
        await client.put("/api/v1/installation", json=layout | {"houses": layout["houses"] * 2})
    ).status == 400
    assert await (await client.get("/api/v1/installation")).json() == layout
    pool = {
        "common": {"url": "stratum+tcp://pool.example:3333", "user": "worker", "password": "secret"},
        "overrides": {},
        "logins": {},
    }
    response = await client.put("/api/v1/pools", json=pool)
    assert response.status == 200
    result = await response.json()
    assert result["common"]["password"] == "" and result["common"]["password_set"]
    assert (await client.put("/api/v1/pools", json=result)).status == 200
    assert service.devices.pool_settings(False)["common"]["password"] == "secret"
    cloud = await (await client.get("/api/v1/cloud")).json()
    assert cloud == {"linked": False, "installation_id": "", "url": "", "connected": False, "error": ""}
    assert (
        await client.post("/api/v1/cloud/link", json={}, headers={"Origin": "https://evil.example"})
    ).status == 403


async def test_local_bad_json_and_unknown_routes(local):
    _, client = local
    assert (await client.put("/api/v1/heating", data=b"{bad")).status == 400
    assert (await client.put("/api/v1/heating", data=b'{"target":NaN}')).status == 400
    assert (await client.get("/api/v1/unknown")).status == 404
    assert (await client.put("/api/v1/devices/unknown/power-target", json={"watts": 300})).status == 404


async def test_commands_audit_peer_details_and_failures_without_secrets(local):
    import json
    from unittest.mock import AsyncMock

    service, client = local
    service.sensors.switch = AsyncMock(return_value={"state": "OFF"})
    response = await client.put(
        "/api/v1/sensors/test-plug/switch",
        json={"state": "OFF"},
        headers={"X-Forwarded-For": "203.0.113.66", "Authorization": "Bearer SECRET"},
    )
    assert response.status == 200
    await client.put("/api/v1/heating?token=SECRET", data=b'{"password":"SECRET",bad}')
    await client.post(
        "/api/v1/cloud/link", json={"pairing_code": "SECRET"}, headers={"Origin": "https://evil.example"}
    )
    records = [
        json.loads(line)
        for p in service.installation.directory.glob("history-*.jsonl")
        for line in p.read_text().splitlines()
    ]
    commands = [r for r in records if r.get("action")]
    assert len(commands) == 3
    data = commands[0]["data"]
    assert data["parameters"] == {"state": "OFF"}
    assert data["client_ip"] == "127.0.0.1"
    assert data["source"] == "local"
    assert data["actor"] == "unauthenticated_local"
    assert data["request_id"]
    assert [r["data"]["http_status"] for r in commands] == [200, 400, 403]
    assert "SECRET" not in json.dumps(commands)


async def test_cloud_command_audit_is_distinct_from_local_caller(local):
    import json
    from unittest.mock import AsyncMock

    from chauffassistant.v1.handlers.local import LocalHandlers

    service, _ = local
    service.sensors.switch = AsyncMock(return_value={"state": "ON"})
    await LocalHandlers(service).dispatch(
        "PUT",
        "/api/v1/sensors/plug/switch",
        b'{"state":"ON"}',
        remote=True,
        audit={"request_id": "cloud-request"},
    )
    record = json.loads(
        next(service.installation.directory.glob("history-*.jsonl")).read_text().splitlines()[-1]
    )
    assert record["data"]["source"] == "cloud"
    assert record["data"]["actor"] == "cloud_relay"
    assert record["data"]["client_ip"] is None
    assert record["data"]["parameters"] == {"state": "ON"}


def test_only_trusted_loopback_proxy_can_supply_client_ip():
    from types import SimpleNamespace

    from chauffassistant.v1.handlers.audit import context, parameters

    assert (
        context(SimpleNamespace(remote="192.0.2.1", headers={"X-ChauffAssistant-Client-IP": "203.0.113.1"}))[
            "client_ip"
        ]
        == "192.0.2.1"
    )
    assert (
        context(SimpleNamespace(remote="127.0.0.1", headers={"X-ChauffAssistant-Client-IP": "192.0.2.10"}))[
            "client_ip"
        ]
        == "192.0.2.10"
    )
    assert parameters("/api/v1/devices/id/credentials", {"password": "secret", "username": "secret"}) == {}
    assert parameters("/api/v1/heating", {"target": float("inf")}) == {}
