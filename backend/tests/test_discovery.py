import socket
from types import SimpleNamespace

import pytest
from chauffassistant.models.errors import APIError
from chauffassistant.services.devices import Devices, discovery_hosts
from chauffassistant.settings import Settings


async def test_discovery_uses_runtime_network_configuration_alongside_encrypted_preferences(tmp_path):
    visited = []

    async def probe(host):
        visited.append(host)
        return {"id": host}

    settings = Settings(_env_file=None, discovery_cidr="192.168.50.0/30")
    service = Devices(tmp_path, settings=settings, prober=probe)
    service.preferences.update("miner", {"name": "Salon"})
    found = await service.discover()
    assert sorted(visited) == ["192.168.50.1", "192.168.50.2"]
    assert len(found) == 2
    assert service.settings is settings
    assert service.preferences.get("miner")["name"] == "Salon"


async def test_probe_reads_saved_name_without_confusing_preferences_and_settings(tmp_path, monkeypatch):
    async def exchange(*args, **kwargs):
        return "STATUS=S,MODEL=Nano3s,DNA=123,LVERSION=test"

    monkeypatch.setattr("chauffassistant.services.devices.exchange", exchange)
    service = Devices(tmp_path)
    service.preferences.update("avalon-123", {"name": "Mineur séjour"})
    device = await service.probe("192.168.50.1")
    assert device["name"] == "Mineur séjour"
    assert device["id"] == "avalon-123"


async def test_braiins_identity_is_discovered_when_bosminer_is_stopped(tmp_path, monkeypatch):
    from chauffassistant.models.errors import APIError

    async def exchange(host, command, *, json_mode=False):
        if json_mode and command == "version":
            return {"STATUS": [{"STATUS": "S", "Description": "BOSer boser-openwrt"}], "VERSION": []}
        raise APIError(502, "BOSminer indisponible")

    async def graph(self, query, variables=None):
        return {
            "bosminer": {"info": {"modelName": "Antminer S9"}},
            "bos": {"info": {"version": {"full": "2022-09-27-22.08.1-plus"}}},
        }

    monkeypatch.setattr("chauffassistant.services.devices.exchange", exchange)
    monkeypatch.setattr("chauffassistant.drivers.miners.Braiins.graph", graph)
    service = Devices(tmp_path)
    device = await service.probe("192.168.50.2")
    assert device["model"] == "Antminer S9"
    assert device["id"] == "braiins-192-168-50-2"
    assert service.entries[device["id"]]["driver"].capabilities()["authenticate"]
    await service.close()


@pytest.mark.parametrize("virtual_first", [True, False])
def test_auto_discovery_ignores_incompatible_virtual_adapters(monkeypatch, virtual_first):
    def address(ip, mask):
        return SimpleNamespace(family=socket.AF_INET, address=ip, netmask=mask)

    interfaces = [
        ("Ethernet", [address("192.168.1.43", "255.255.255.0")]),
        ("WSL", [address("172.20.0.1", "255.255.0.0")]),
        ("unconfigured", [address("169.254.1.2", "255.255.0.0")]),
        ("loopback", [address("127.0.0.1", "255.0.0.0")]),
    ]
    monkeypatch.setattr(
        "chauffassistant.services.devices.psutil.net_if_addrs",
        lambda: dict(reversed(interfaces) if virtual_first else interfaces),
    )
    hosts = discovery_hosts()
    assert len(hosts) == 254
    assert "192.168.1.1" in hosts and "192.168.1.254" in hosts
    assert all(host.startswith("192.168.1.") for host in hosts)


@pytest.mark.parametrize("cidr", ["172.20.0.0/16", "8.8.8.0/24", "::1/128"])
def test_explicit_discovery_network_remains_strict(cidr):
    with pytest.raises(APIError, match="IPv4 privés"):
        discovery_hosts(cidr)


def test_auto_discovery_keeps_global_address_limit(monkeypatch):
    monkeypatch.setattr(
        "chauffassistant.services.devices.psutil.net_if_addrs",
        lambda: {
            "a": [SimpleNamespace(family=socket.AF_INET, address="192.168.0.1", netmask="255.255.252.0")],
            "b": [SimpleNamespace(family=socket.AF_INET, address="192.168.4.1", netmask="255.255.252.0")],
        },
    )
    with pytest.raises(APIError, match="1024"):
        discovery_hosts()


async def test_manual_discovery_remembers_private_address_and_survives_restart(tmp_path, monkeypatch):
    visited = []

    async def probe(host):
        visited.append(host)
        return {"id": host}

    service = Devices(tmp_path, prober=probe)
    assert await service.discover("192.168.1.88") == [{"id": "192.168.1.88"}]
    monkeypatch.setattr("chauffassistant.services.devices.discovery_hosts", lambda _: ["192.168.1.190"])
    service = Devices(tmp_path, prober=probe)
    found = await service.discover()
    assert len(found) == 2 and visited == ["192.168.1.88", "192.168.1.88", "192.168.1.190"]
    for host in ["8.8.8.8", "127.0.0.1", "169.254.1.1", "0.0.0.0", "::1", "http://192.168.1.1", 123]:
        with pytest.raises(APIError):
            await service.discover(host)


async def test_discovery_reports_progress_joins_existing_scan_and_finishes_all_hosts(tmp_path, monkeypatch):
    import asyncio

    release = asyncio.Event()
    first = asyncio.Event()

    async def probe(host):
        if host.endswith(".88"):
            first.set()
        else:
            await release.wait()
        return {"id": host}

    monkeypatch.setattr(
        "chauffassistant.services.devices.discovery_hosts", lambda _: ["192.168.1.88", "192.168.1.190"]
    )
    service = Devices(tmp_path, prober=probe)
    status = service.start_discovery()
    await first.wait()
    assert service.start_discovery()["id"] == status["id"]
    progress = service.discovery_status()
    assert progress["running"] and progress["completed"] == 1 and progress["total"] == 2
    assert progress["found"] == [{"id": "192.168.1.88"}]
    progress["found"].clear()  # The status response cannot mutate the running job.
    release.set()
    assert len(await service.discover()) == 2
    assert not service.discovery_status()["running"]
    assert service.discovery_status()["completed"] == 2
    assert len(service.discovery_status()["found"]) == 2


async def test_shutdown_cancels_background_discovery(tmp_path, monkeypatch):
    import asyncio

    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def probe(host):
        started.set()
        try:
            await asyncio.sleep(100)
        finally:
            cancelled.set()

    service = Devices(tmp_path, prober=probe)
    service.start_discovery("192.168.1.88")
    await started.wait()
    await service.close()
    assert cancelled.is_set()
    assert service.scan_task.done()
    assert service.discovery_status()["state"] == "cancelled"


async def test_explicit_routed_network_is_scanned_and_remembered(tmp_path):
    visited = []

    async def probe(host):
        visited.append(host)
        return {"id": host}

    service = Devices(tmp_path, prober=probe)
    assert len(await service.discover("192.168.1.0/30")) == 2
    assert visited == ["192.168.1.1", "192.168.1.2"]
    visited.clear()
    await Devices(tmp_path, prober=probe).discover()
    assert visited == ["192.168.1.1", "192.168.1.2"]
    for network in ["10.0.0.0/8", "8.8.8.0/24", "::/24"]:
        with pytest.raises(APIError):
            await service.discover(network)
    assert service.preferences.get("__discovery__")["network"] == "192.168.1.0/30"


async def test_discovery_http_contract_starts_immediately_and_shares_status(tmp_path):
    import asyncio

    from chauffassistant.v1.handlers.local import LocalHandlers

    release = asyncio.Event()

    async def probe(host):
        await release.wait()
        return {"id": host}

    devices = Devices(tmp_path, prober=probe)
    handler = LocalHandlers(SimpleNamespace(devices=devices))
    status = await handler.route("POST", "/api/v1/devices/discovery", {}, {"host": "192.168.1.88"})
    assert status["running"] and status["total"] == 1
    current = await handler.route("GET", "/api/v1/devices/discovery", {}, {})
    assert current["id"] == status["id"]
    joined = await handler.route("POST", "/api/v1/devices/discovery", {}, {})
    assert joined["id"] == status["id"]
    release.set()
    await devices.scan_task
    current = await handler.route("GET", "/api/v1/devices/discovery", {}, {})
    assert current["state"] == "completed" and current["completed"] == 1
