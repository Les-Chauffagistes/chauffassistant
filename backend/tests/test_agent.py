import base64
from datetime import timedelta

import pytest
from chauffassistant.models.protocol import now, stamp
from chauffassistant.services.agent import Agent
from chauffassistant.v1.handlers.origin import same_origin


@pytest.mark.parametrize(
    "host,origin,valid",
    [
        ("192.168.1.4:8080", "http://192.168.1.4:8080", True),
        ("server.local", "", True),
        ("localhost:8080", "null", False),
        ("evil.example", "", False),
        ("192.168.1.4", "https://evil.example", False),
    ],
)
def test_lan_admin_origin(host, origin, valid):
    assert same_origin(host, origin) == valid


async def test_mutation_is_not_replayed_after_restart(tmp_path):
    calls = []

    async def dispatch(*args, **kwargs):
        calls.append(args)
        return {"ok": True}

    agent = Agent(tmp_path, dispatch, None)
    config = {"url": "https://cloud.example", "installation_id": "i" * 64, "token": "t" * 64}
    agent.config = config
    request = {
        "id": "r" * 32,
        "method": "PUT",
        "path": "/api/v1/devices/miner/power-target",
        "body": base64.b64encode(b'{"watts":300}').decode(),
        "deadline": stamp(now() + timedelta(seconds=40)),
    }
    first = await agent.execute(config, request)
    assert first["status"] == 200 and len(calls) == 1
    restarted = Agent(tmp_path, dispatch, None)
    restarted.config = config
    assert await restarted.execute(config, request) == first and len(calls) == 1
    changed = request | {"body": base64.b64encode(b'{"watts":400}').decode()}
    assert (await restarted.execute(config, changed))["status"] == 409 and len(calls) == 1
    restarted.ledger[next(iter(restarted.ledger))].pop("response")
    assert (await restarted.execute(config, request))["status"] == 409 and len(calls) == 1


async def test_expired_and_unlinked_commands_never_execute(tmp_path):
    calls = []

    async def dispatch(*args, **kwargs):
        calls.append(args)
        return {}

    agent = Agent(tmp_path, dispatch, None)
    config = {"installation_id": "i" * 64}
    request = {
        "id": "r" * 32,
        "method": "PUT",
        "path": "/api/v1/heating",
        "deadline": stamp(now() - timedelta(seconds=1)),
    }
    assert (await agent.execute(config, request))["status"] == 400
    request["deadline"] = stamp(now() + timedelta(seconds=30))
    assert (await agent.execute(config, request))["status"] == 410
    assert not calls
