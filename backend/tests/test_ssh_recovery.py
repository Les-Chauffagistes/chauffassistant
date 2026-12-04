from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import asyncssh
import pytest
from chauffassistant.drivers.miners import Braiins
from chauffassistant.models.errors import APIError
from chauffassistant.services.devices import Devices


@pytest.mark.parametrize("closed, attempts", [(True, 1), (False, 0)])
async def test_authenticated_web_session_does_not_prevent_ssh_reconnection(tmp_path, closed, attempts):
    service = Devices(tmp_path)
    driver = Braiins("192.0.2.1", "S19", "26.08-plus")
    driver.authenticated = True
    driver.ssh = SimpleNamespace(is_closed=lambda: closed)
    driver.authenticate = AsyncMock()
    service.preferences.update("miner", {"username": "test", "password": "test"})
    entry = {"driver": driver, "device": {"id": "miner"}, "last_auth": 0}
    await service.auto_connect(entry)
    assert driver.authenticate.await_count == attempts
    if closed:
        last_attempt = entry["last_auth"]
        await service.auto_connect(entry)
        assert driver.authenticate.await_count == 1
        assert entry["last_auth"] == last_attempt


async def test_interrupted_ssh_channel_is_invalidated_with_clear_error():
    driver = Braiins("192.0.2.1", "S19", "26.08-plus")
    connection = Mock()
    connection.is_closed.return_value = False
    connection.create_process.side_effect = asyncssh.ChannelOpenError(2, "SSH connection closed")
    driver.ssh = connection
    with pytest.raises(APIError, match="reconnexion automatique"):
        await driver.remote("cat /etc/bosminer.toml")
    assert driver.ssh is None
    connection.close.assert_called_once()
