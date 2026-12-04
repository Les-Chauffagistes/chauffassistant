import json

import pytest
from aiohttp.test_utils import TestClient, TestServer
from chauffassistant.init import create_local_app
from chauffassistant.models.errors import APIError
from chauffassistant.repositories.storage import write_json
from chauffassistant.services.local import Local
from chauffassistant.services.updates import Updates
from chauffassistant.settings import Settings
from test_distribution import signed_release


def test_update_handoff_is_signed_and_refuses_downgrades(tmp_path):
    public, envelope, data = signed_release()
    updates = Updates(
        Settings(
            _env_file=None,
            state_dir=tmp_path / "state",
            update_base_url="https://example.com",
            update_public_key=public,
            update_platform="linux-x64",
            update_managed=True,
        ),
        "0.2.0",
    )
    updates.directory.mkdir()
    write_json(updates.directory / "manifest.json", envelope)
    write_json(updates.directory / "ready.json", {"version": data["version"], "platform": "linux-x64"})
    (updates.directory / data["assets"][0]["name"]).write_bytes(b"installer")
    assert updates.install()["accepted"]
    updates.version = "0.2.2"
    with pytest.raises(APIError):
        updates.install()


async def test_remote_installation_and_cloud_installation_are_forbidden(tmp_path):
    from chauffassistant.v1.handlers.local import LocalHandlers

    service = Local(tmp_path / "state", zigbee_dir=tmp_path / "zigbee")
    await service.auth.setup({"enabled": False})
    service.updates.install = lambda: {"accepted": True}
    async with TestClient(TestServer(create_local_app(service, background=False))) as client:
        response = await client.post(
            "/api/v1/updates/install", json={}, headers={"X-ChauffAssistant-Client-IP": "192.168.1.99"}
        )
        assert response.status == 403
        response = await client.post("/api/v1/updates/install", json={})
        assert response.status == 200
        response = await client.post(
            "/api/v1/updates/install", json={}, headers={"Origin": "https://evil.example"}
        )
        assert response.status == 403
    with pytest.raises(APIError):
        await LocalHandlers(service).dispatch("POST", "/api/v1/updates/install", b"{}", remote=True)


async def test_unsigned_download_is_not_accepted_and_never_queued(tmp_path):
    updates = Updates(Settings(_env_file=None, state_dir=tmp_path / "state"), "dev")
    assert not updates.status()["enabled"]
    with pytest.raises(APIError):
        await updates.download()
    assert not (updates.directory / "install-request.json").exists()


def test_windows_com_port_is_valid_configuration(tmp_path):
    from chauffassistant.services.sensors import Sensors

    sensor = Sensors(tmp_path, settings=Settings(_env_file=None, zigbee_serial_port="COM3"))
    assert sensor.config["port"] == "COM3"


@pytest.mark.parametrize("payload,accepted", [(b"installer", True), (b"corrupt", False)])
async def test_download_verifies_before_marking_ready(tmp_path, payload, accepted):
    from types import SimpleNamespace

    public, envelope, _ = signed_release()

    class Response:
        status = 200

        def __init__(self, data):
            self.data = data
            self.content = self

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def read(self, limit):
            return self.data[:limit]

        async def iter_chunked(self, size):
            yield self.data

    replies = iter([Response(json.dumps(envelope).encode()), Response(payload)])
    settings = Settings(
        _env_file=None,
        state_dir=tmp_path / "state",
        update_base_url="https://example.com",
        update_public_key=public,
        update_platform="linux-x64",
        update_managed=True,
    )
    updates = Updates(settings, "0.2.0")
    updates.client = SimpleNamespace(get=lambda *args, **kwargs: next(replies))
    assert (await updates.check())["available"]
    if accepted:
        assert (await updates.download())["downloaded"]
        assert (updates.directory / "ready.json").exists()
    else:
        with pytest.raises(APIError):
            await updates.download()
        assert not (updates.directory / "ready.json").exists()
    assert not list(updates.directory.glob("*.part"))
    assert not (updates.directory / "install-request.json").exists()
