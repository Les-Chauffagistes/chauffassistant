import asyncio
import json

import pytest
from aiohttp.test_utils import TestClient, TestServer
from chauffassistant.init import create_local_app
from chauffassistant.models.errors import APIError
from chauffassistant.services.local import Local
from chauffassistant.services.local_auth import COOKIE, LocalAuth
from chauffassistant.v1.handlers.local import LocalHandlers

PASSWORD = "a long local password"
NEW_PASSWORD = "a different local password"


@pytest.fixture
async def instance(tmp_path):
    service = Local(tmp_path / "state", zigbee_dir=tmp_path / "zigbee")
    async with TestClient(TestServer(create_local_app(service, background=False))) as client:
        yield service, client


async def protected(client):
    response = await client.post(
        "/api/v1/auth/setup", json={"enabled": True, "username": "admin", "password": PASSWORD}
    )
    assert response.status == 200
    return response.cookies[COOKIE].value


async def test_first_start_open_choice_and_later_account(instance):
    service, client = instance
    assert (await (await client.get("/api/v1/auth/status")).json())["configured"] is False
    for route in ("devices", "sensors/events", "installation"):
        assert (await client.get("/api/v1/" + route)).status == 403
    response = await client.post("/api/v1/auth/setup", json={"enabled": False})
    assert response.status == 200
    assert (await client.get("/api/v1/devices")).status == 200
    assert LocalAuth(service.state_dir).configured
    assert not LocalAuth(service.state_dir).enabled
    assert (await client.post("/api/v1/auth/setup", json={"enabled": False})).status == 409
    assert (
        await client.post("/api/v1/auth/account", json={"username": "admin", "password": "short"})
    ).status == 400
    response = await client.post("/api/v1/auth/account", json={"username": "admin", "password": PASSWORD})
    assert (await response.json())["authenticated"]
    cookie = response.cookies[COOKIE]
    assert cookie["httponly"] and cookie["samesite"] == "Strict" and cookie["path"] == "/"
    assert int(cookie["max-age"]) == 8 * 3600
    assert PASSWORD not in service.auth.path.read_text()
    client.session.cookie_jar.clear()
    assert (await client.get("/api/v1/devices")).status == 401
    assert (await client.get("/api/v1/sensors/events")).status == 401
    assert (await client.get("/api/v1/health")).status == 200


async def test_login_logout_password_change_and_session_revocation(instance):
    service, client = instance
    first = await protected(client)
    login = await client.post("/api/v1/auth/login", json={"username": "admin", "password": PASSWORD})
    second = login.cookies[COOKIE].value
    wrong = await client.put(
        "/api/v1/auth/account", json={"current_password": "wrong", "password": NEW_PASSWORD}
    )
    assert wrong.status == 401 and service.auth.authenticated(first)
    changed = await client.put(
        "/api/v1/auth/account", json={"current_password": PASSWORD, "password": NEW_PASSWORD}
    )
    assert changed.status == 200
    assert not service.auth.authenticated(first) and not service.auth.authenticated(second)
    assert (await client.get("/api/v1/installation")).status == 200
    third = changed.cookies[COOKIE].value
    assert (await client.post("/api/v1/auth/logout", json={})).status == 200
    assert not service.auth.authenticated(third)
    assert (await client.get("/api/v1/devices")).status == 401
    assert (
        await client.post("/api/v1/auth/login", json={"username": "admin", "password": PASSWORD})
    ).status == 401
    assert (
        await client.post("/api/v1/auth/login", json={"username": "admin", "password": NEW_PASSWORD})
    ).status == 200
    restarted = LocalAuth(service.state_dir)
    assert restarted.enabled and not restarted.authenticated(third)
    assert await restarted.login("admin", NEW_PASSWORD)
    assert not any(password in service.auth.path.read_text() for password in (PASSWORD, NEW_PASSWORD))
    records = [
        json.loads(line)
        for file in service.installation.directory.glob("history-*.jsonl")
        for line in file.read_text().splitlines()
    ]
    assert not any(password in json.dumps(records) for password in (PASSWORD, NEW_PASSWORD))
    logout = next(record for record in records if record["data"]["path"] == "/api/v1/auth/logout")
    assert logout["data"]["actor"] == "local_admin"


async def test_browser_origin_form_posts_and_malformed_requests_are_rejected(instance):
    _, client = instance
    assert (
        await client.post(
            "/api/v1/auth/setup", json={"enabled": False}, headers={"Origin": "http://evil.example"}
        )
    ).status == 403
    assert (await client.post("/api/v1/auth/setup", data='{"enabled":false}')).status == 415
    assert (
        await client.post("/api/v1/auth/setup", data="broken", headers={"Content-Type": "application/json"})
    ).status == 400
    await protected(client)
    assert (
        await client.put("/api/v1/installation", json={}, headers={"Origin": "http://evil.example"})
    ).status == 403
    assert (await client.post("/api/v1/auth/logout", json={}, headers={"Origin": "null"})).status == 403
    assert (await client.post("/api/v1/auth/logout", json={})).status == 200


async def test_disable_requires_current_password_then_access_is_public(instance):
    service, client = instance
    token = await protected(client)
    assert (await client.delete("/api/v1/auth/account", json={"current_password": "wrong"})).status == 401
    assert (await client.delete("/api/v1/auth/account", json={"current_password": PASSWORD})).status == 200
    assert not service.auth.enabled and not service.auth.authenticated(token)
    assert (await client.get("/api/v1/devices")).status == 200


async def test_attempt_limit_expiry_and_cloud_cannot_bypass_account(instance):
    service, client = instance
    token = await protected(client)
    handler = LocalHandlers(service)
    for route in ("/api/v1/devices", "/api/v1/auth/setup", "/api/v1/auth/account"):
        with pytest.raises(APIError) as rejected:
            await handler.dispatch("GET", route, remote=True)
        assert rejected.value.status == 403
    service.auth.sessions = {key: 0 for key in service.auth.sessions}
    assert not service.auth.authenticated(token)
    assert (await client.get("/api/v1/sensors/events")).status == 401
    for _ in range(10):
        assert (
            await client.post("/api/v1/auth/login", json={"username": "admin", "password": "wrong"})
        ).status == 401
    assert (
        await client.post("/api/v1/auth/login", json={"username": "admin", "password": PASSWORD})
    ).status == 429


async def test_open_sensor_stream_closes_after_logout(instance):
    service, client = instance
    await protected(client)
    response = await client.get("/api/v1/sensors/events")
    assert response.status == 200
    async with asyncio.timeout(2):
        assert b"retry:" in await response.content.readuntil(b"\n\n")
        assert b"event: update" in await response.content.readuntil(b"\n\n")
        await client.post("/api/v1/auth/logout", json={})
        assert await response.content.read() == b""
    assert not service.sensors.subscribers


def test_corrupt_auth_configuration_does_not_restore_public_access(tmp_path):
    (tmp_path / "local-auth.json").write_text(json.dumps({"configured": True, "enabled": "yes"}))
    with pytest.raises(APIError):
        LocalAuth(tmp_path)
