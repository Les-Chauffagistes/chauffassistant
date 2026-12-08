"""Discovery, per-device serialization, encrypted preferences and pool configuration."""

import asyncio
import copy
import ipaddress
import socket
import time
from urllib.parse import urlsplit

import psutil
from chauff_cmn.logging import logger as log

from chauffassistant.drivers.axeos import AxeOS
from chauffassistant.drivers.braiins_queries import READ_IDENTITY
from chauffassistant.drivers.miners import Avalon, Braiins, exchange, field
from chauffassistant.models.errors import APIError, require
from chauffassistant.models.protocol import stamp
from chauffassistant.repositories.storage import EncryptedSettings
from chauffassistant.settings import Settings


def discovery_hosts(cidr=None):
    networks = []
    if cidr:
        networks.append(ipaddress.ip_network(cidr, strict=False))
    else:
        for addresses in psutil.net_if_addrs().values():
            for address in addresses:
                if address.family != socket.AF_INET or not address.netmask:
                    continue
                try:
                    network = ipaddress.ip_network(f"{address.address}/{address.netmask}", strict=False)
                    ip = ipaddress.ip_address(address.address)
                    # Virtual adapters (WSL, VPN, Docker) may expose very large
                    # networks. Ignore them instead of blocking the usable LAN.
                    if (
                        ip.is_private
                        and not ip.is_loopback
                        and not ip.is_link_local
                        and network.is_private
                        and 22 <= network.prefixlen <= 30
                    ):
                        networks.append(network)
                except ValueError:
                    continue
    hosts = set()
    for network in networks:
        require(
            network.version == 4 and network.is_private and 22 <= network.prefixlen <= 30,
            "Découverte limitée aux réseaux IPv4 privés /22 à /30",
        )
        hosts.update(str(ip) for ip in network.hosts())
    require(hosts and len(hosts) <= 1024, "Configurez DISCOVERY_CIDR : 1024 adresses privées maximum")
    return sorted(hosts, key=ipaddress.ip_address)


class Devices:
    def __init__(self, directory, *, settings=None, prober=None):
        self.prober = prober or self.probe
        self.settings = settings or Settings()
        self.preferences = EncryptedSettings(directory)
        self.entries, self.guard = {}, None
        self.scan_lock, self.pool_lock = asyncio.Lock(), asyncio.Lock()
        self.poll_limit = asyncio.Semaphore(8)
        self.scan_task = None
        self.scan = {
            "id": "",
            "running": False,
            "state": "idle",
            "target": "",
            "total": 0,
            "completed": 0,
            "found": [],
            "error": "",
        }

    async def close(self):
        if self.scan_task and not self.scan_task.done():
            self.scan_task.cancel()
            await asyncio.gather(self.scan_task, return_exceptions=True)
            self.scan.update(running=False, state="cancelled")
        for entry in self.entries.values():
            if isinstance(entry["driver"], Braiins):
                await entry["driver"].close()

    async def _tcp_identity(self, host):
        try:
            raw = await exchange(host, "version")
            require(field(raw, "MODEL").lower().replace(" ", "") == "nano3s", "Modèle non pris en charge")
            driver = Avalon(host, firmware=field(raw, "LVERSION"))
            identifier = "avalon-" + (field(raw, "DNA") or host.replace(".", "-"))
            name, manufacturer, driver_name = "Avalon Nano 3S", "Canaan", "avalon"
        except (APIError, ValueError, OSError, TimeoutError):
            version = await exchange(host, "version", json_mode=True)

            def component(v):
                return "bosminer" in v.lower() or "boser" in v.lower()

            firmware = next(
                (str(v) for row in version.get("VERSION", []) for k, v in row.items() if component(k)), ""
            ) or next(
                (s.get("Description", "") for s in version["STATUS"] if component(s.get("Description", ""))),
                "",
            )
            require(firmware, "Firmware non pris en charge")
            try:
                details = await exchange(host, "devdetails", json_mode=True)
            except (APIError, ValueError, OSError, TimeoutError):
                # BOSer remains reachable when BOSminer is stopped. Its public
                # GraphQL identity can identify the device without starting it.
                details = {}
            model = next((d["Model"] for d in details.get("DEVDETAILS", []) if d.get("Model")), "")
            driver = Braiins(host, model, firmware, known_hosts=self.settings.ssh_known_hosts)
            try:
                identity = await driver.graph(READ_IDENTITY)
                driver.model = identity.get("bosminer", {}).get("info", {}).get("modelName") or model
                driver.firmware = (
                    identity.get("bos", {}).get("info", {}).get("version", {}).get("full") or firmware
                )
                driver.controlled = driver.firmware.endswith(("22.08.1-plus", "26.08-plus", "26.10-plus"))
                driver.modern = driver.firmware.endswith(("26.08-plus", "26.10-plus"))
            except asyncio.CancelledError:
                await driver.close()
                raise
            except (APIError, ValueError, OSError, TimeoutError):
                pass
            if not driver.model:
                await driver.close()
                raise APIError(400, "Modèle Braiins indisponible")
            identifier = "braiins-" + host.replace(".", "-")
            name, manufacturer, driver_name = driver.model, "Bitmain", "braiins-bosminer"
        return driver, identifier, name, manufacturer, driver_name

    async def _axe_identity(self, host):
        info = AxeOS.validate(await AxeOS.request(host))
        driver = AxeOS(host, info)
        return driver, "axeos-" + host.replace(".", "-"), driver.model, "Bitaxe", "axeos"

    async def probe(self, host):
        # Probe HTTP and port 4028 concurrently: an HTTP-only Bitaxe must not
        # wait behind two TCP timeouts on every scanned address.
        tasks = {asyncio.create_task(self._tcp_identity(host)), asyncio.create_task(self._axe_identity(host))}
        pending = tasks.copy()
        identity = None
        try:
            while pending and identity is None:
                done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    try:
                        result = task.result()
                        if identity is None:
                            identity = result
                        elif isinstance(result[0], Braiins):
                            await result[0].close()
                    except (APIError, ValueError, OSError, TimeoutError):
                        pass
        finally:
            for task in pending:
                task.cancel()
            remaining = await asyncio.gather(*pending, return_exceptions=True)
            for result in remaining:
                if isinstance(result, tuple) and isinstance(result[0], Braiins):
                    await result[0].close()
        require(identity, "Aucun mineur compatible : vérifiez l’adresse IP et l’accès HTTP/port 4028", 502)
        driver, identifier, name, manufacturer, driver_name = identity
        previous = self.entries.get(identifier)
        if previous:
            if previous["device"]["ip_address"] == host:
                if isinstance(driver, Braiins):
                    await driver.close()
                return previous["device"]
            if isinstance(previous["driver"], Braiins):
                await previous["driver"].close()
        device = {
            "id": identifier,
            "name": self.preferences.get(identifier).get("name") or name,
            "type": "miner",
            "manufacturer": manufacturer,
            "model": driver.model,
            "firmware": driver.firmware,
            "driver": driver_name,
            "ip_address": host,
            "online": True,
            "last_seen": stamp(),
            "created_at": stamp(),
            "updated_at": stamp(),
            "control_mode": "manual",
        }
        self.entries[identifier] = {
            "device": device,
            "driver": driver,
            "status": {},
            "lock": asyncio.Lock(),
            "last_auth": 0,
        }
        return device

    def discovery_status(self):
        return copy.deepcopy(self.scan)

    def _discovery_targets(self, host):
        saved = self.preferences.get("__discovery__")
        if host is not None:
            require(isinstance(host, str), "Adresse IPv4 privée requise")
            if "/" in host:
                try:
                    host = str(ipaddress.ip_network(host, strict=False))
                    hosts = discovery_hosts(host)
                except ValueError:
                    raise APIError(400, "Adresse IPv4 privée ou réseau CIDR requis") from None
                self.preferences.update("__discovery__", saved | {"network": host})
                return hosts, host, False
            try:
                address = ipaddress.ip_address(host)
            except ValueError:
                raise APIError(400, "Adresse IPv4 privée requise") from None
            require(
                address.version == 4
                and address.is_private
                and not address.is_loopback
                and not address.is_link_local
                and not address.is_unspecified,
                "Adresse IPv4 privée requise",
            )
            return [str(address)], str(address), True
        known = saved.get("hosts", []) + [e["device"]["ip_address"] for e in self.entries.values()]
        network = saved.get("network") or self.settings.discovery_cidr
        try:
            hosts = discovery_hosts(network)
        except APIError:
            if not known:
                raise
            hosts = []
        target = network or (f"{hosts[0]} – {hosts[-1]}" if hosts else "Adresses enregistrées")
        return list(dict.fromkeys(known + hosts)), target, False

    def start_discovery(self, host=None):
        # Joining the startup/manual scan is idempotent, even across browsers.
        if self.scan["running"]:
            return self.discovery_status()
        hosts, target, single = self._discovery_targets(host)
        self.scan = {
            "id": stamp(),
            "running": True,
            "state": "running",
            "target": target,
            "total": len(hosts),
            "completed": 0,
            "found": [],
            "error": "",
        }
        self.scan_task = asyncio.create_task(self._run_discovery(hosts, single))
        return self.discovery_status()

    async def discover(self, host=None):
        self.start_discovery(host)
        results = await asyncio.shield(self.scan_task)
        if self.scan["error"]:
            raise APIError(502, self.scan["error"])
        return results

    async def _run_discovery(self, hosts, single):
        semaphore = asyncio.Semaphore(24)
        results = []
        tasks = []

        async def probe(address):
            async with semaphore:
                try:
                    # The deadline applies per address, not to the whole subnet.
                    async with asyncio.timeout(10):
                        device = await self.prober(address)
                    results.append(device)
                    self.scan["found"].append(copy.deepcopy(device))
                except (APIError, OSError, TimeoutError, ValueError) as error:
                    if single:
                        self.scan["error"] = (
                            str(error)
                            or "Le mineur ne répond pas ; vérifiez son adresse et les ports HTTP/4028."
                        )
                finally:
                    self.scan["completed"] += 1

        try:
            async with self.scan_lock:
                tasks = [asyncio.create_task(probe(address)) for address in hosts]
                await asyncio.gather(*tasks)
            if results:
                saved = self.preferences.get("__discovery__")
                addresses = [device.get("ip_address", device.get("id")) for device in results]
                addresses = [address for address in addresses if address in hosts]
                self.preferences.update(
                    "__discovery__",
                    saved | {"hosts": list(dict.fromkeys(saved.get("hosts", []) + addresses))[:64]},
                )
            self.scan["state"] = "failed" if self.scan["error"] else "completed"
            return results
        except asyncio.CancelledError:
            self.scan["state"] = "cancelled"
            raise
        except Exception:
            self.scan["state"] = "failed"
            self.scan["error"] = "Recherche interrompue ; consultez le journal du serveur."
            log.exception("miner discovery failed")
            return results
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            self.scan["running"] = False

    async def auto_connect(self, entry):
        driver = entry["driver"]
        if (
            not isinstance(driver, Braiins)
            or not driver.controlled
            or (driver.authenticated and driver.ssh is not None and not driver.ssh.is_closed())
            or time.monotonic() - entry["last_auth"] < 30
        ):
            return
        saved = self.preferences.get(entry["device"]["id"])
        entry["last_auth"] = time.monotonic()
        attempts = [(saved["username"], saved.get("password", ""))] if saved.get("username") else []
        if ("root", "") not in attempts:
            attempts.append(("root", ""))
        for username, password in attempts:
            try:
                await driver.authenticate(username, password)
                self.preferences.update(
                    entry["device"]["id"], saved | {"username": username, "password": password}
                )
                entry["connection_error"] = ""
                return
            except (APIError, OSError, TimeoutError):
                continue
        entry["connection_error"] = (
            "La connexion root sans mot de passe a échoué. Saisissez les identifiants du mineur."
        )

    async def list(self):
        async def poll(entry):
            async with self.poll_limit, entry["lock"]:
                driver, device = entry["driver"], entry["device"]
                try:
                    async with asyncio.timeout(12):
                        await self.auto_connect(entry)
                        status = await driver.status()
                    entry["status"] = status
                    device.update(online=True, last_seen=stamp(), updated_at=stamp())
                    error = ""
                except (OSError, TimeoutError, APIError, ValueError, KeyError):
                    device["online"] = False
                    error = "Mineur indisponible"
                return copy.deepcopy(device) | {
                    "capabilities": driver.capabilities(),
                    "status": copy.deepcopy(entry["status"]),
                    "error": error,
                    "connection_error": entry.get("connection_error", ""),
                }

        return await asyncio.gather(*(poll(e) for e in list(self.entries.values())))

    async def command(self, identifier, action, body, automated=False):
        fields = {
            "name": {"name"},
            "credentials": {"username", "password"},
            "control-mode": {"mode"},
            "power-target": {"watts", "percent", "mode"},
            "fan": {"watts", "percent", "mode"},
            "mining": {"watts", "percent", "mode"},
            "heat-mode": {"watts", "percent", "mode"},
            "reboot": {"watts", "percent", "mode"},
            "preset": {"id", "mode", "configuration"},
            "performance-mode": {"id", "mode", "configuration"},
            "delete-preset": {"id"},
            "create-preset": {"id", "mode", "configuration"},
            "preset-editor": {
                "id",
                "revision",
                "frequency_mhz",
                "voltage",
                "fan_percent",
                "enabled_boards",
                "tuner_enabled",
                "power_target",
                "frequency_min",
                "frequency_max",
                "voltage_min",
                "voltage_max",
                "boards",
            },
        }
        require(action in fields and not body.keys() - fields[action], "Commande ou champ inconnu")
        if action == "name":
            require(isinstance(body.get("name"), str), "Nom invalide")
        entry = self.entries.get(identifier)
        require(entry, "Mineur introuvable", 404)
        if not automated and self.guard and action not in {"name", "credentials", "create-preset", "preset-editor"}:
            await self.guard(identifier, action, body.get("mode", ""))
        async with entry["lock"]:
            driver = entry["driver"]
            if action == "name":
                name = body.get("name", "").strip()
                require(0 < len(name) <= 80 and not any(ord(c) < 32 for c in name), "Nom invalide")
                saved = self.preferences.get(identifier) | {"name": name}
                self.preferences.update(identifier, saved)
                entry["device"]["name"] = name
            elif action == "credentials":
                require(isinstance(driver, Braiins), "Authentification non prise en charge")
                username, password = body.get("username", ""), body.get("password", "")
                require(
                    isinstance(username, str)
                    and isinstance(password, str)
                    and 0 < len(username) <= 128
                    and len(password) <= 512,
                    "Identifiants invalides",
                )
                await driver.authenticate(username, password)
                self.preferences.update(
                    identifier,
                    self.preferences.get(identifier) | {"username": username, "password": password},
                )
            elif action == "control-mode":
                require(body.get("mode") in {"manual", "thermostat"}, "Mode invalide")
                entry["device"]["control_mode"] = body["mode"]
            elif action == "preset-editor":
                require(isinstance(driver, Braiins), "Presets non pris en charge")
                await self.auto_connect(entry)
                await driver.save_editor(body)
            elif action == "delete-preset":
                require(isinstance(driver, Braiins), "Presets non pris en charge")
                await self.auto_connect(entry)
                await driver.delete_preset(body.get("id"))
            elif action == "create-preset":
                require(isinstance(driver, Braiins), "Presets non pris en charge")
                await self.auto_connect(entry)
                await driver.create_preset(body.get("id"), body.get("configuration"))
            else:
                await self.auto_connect(entry)
                require(automated or entry["device"]["control_mode"] == "manual", "Mode manuel requis", 409)
                await driver.command(action, body)
        return {"ok": True}

    async def presets(self, identifier, editor=None):
        entry = self.entries.get(identifier)
        require(entry, "Mineur introuvable", 404)
        async with entry["lock"]:
            await self.auto_connect(entry)
            require(isinstance(entry["driver"], Braiins), "Presets non pris en charge")
            return await entry["driver"].presets() if editor is None else await entry["driver"].editor(editor)

    def pool_settings(self, redact=True):
        result = self.preferences.get("__pool_settings__").get("pools") or {
            "common": None,
            "overrides": {},
            "logins": {},
        }
        if redact:
            pools = (
                [result.get("common")]
                + [v.get("pool") for v in result["overrides"].values()]
                + list(result["logins"].values())
            )
            for pool in pools:
                if pool is not None:
                    pool["password_set"] = bool(pool.get("password"))
                    pool["password"] = ""
        return result

    def save_pools(self, config):
        require(not config.keys() - {"common", "overrides", "logins"}, "Configuration de pools invalide")
        old = self.pool_settings(False)
        config = {"common": None, "overrides": {}, "logins": {}} | copy.deepcopy(config)
        require(len(config["overrides"]) <= 1024 and len(config["logins"]) <= 1024)

        def validate_pool(pool, previous):
            if pool is None:
                return
            require(not pool.keys() - {"url", "user", "password", "password_set"})
            if not pool.get("password") and pool.get("password_set"):
                require(previous, "Mot de passe de pool absent")
                pool["password"] = previous.get("password", "")
            pool["password_set"] = False
            pool["url"], pool["user"] = pool.get("url", "").strip(), pool.get("user", "").strip()
            url = urlsplit(pool["url"])
            require(
                url.scheme in {"stratum+tcp", "stratum+ssl", "stratum+tls"}
                and url.hostname
                and not url.username
                and not url.query
                and not url.fragment
                and pool["user"],
                "URL ou worker de pool invalide",
            )
            require(
                all(
                    isinstance(v, str) and len(v) <= 512 and not any(c in v for c in ",|\x00\r\n")
                    for v in (pool["url"], pool["user"], pool.get("password", ""))
                ),
                "Champ de pool invalide",
            )

        validate_pool(config["common"], old.get("common"))
        for key, override in config["overrides"].items():
            require(override.get("mode") in {"inherit", "ignore", "custom"}, "Mode de pool invalide")
            if override["mode"] == "custom":
                require(override.get("pool"), "Pool personnalisée requise")
                validate_pool(override["pool"], old["overrides"].get(key, {}).get("pool"))
            else:
                override["pool"] = None
        for key, login in config["logins"].items():
            require(not login.keys() - {"username", "password", "password_set"})
            if not login.get("password") and login.get("password_set"):
                login["password"] = old["logins"].get(key, {}).get("password", "")
            require(
                all(
                    isinstance(v, str) and len(v) <= 128 and not any(c in v for c in ",|\x00\r\n")
                    for v in (login.get("username", ""), login.get("password", ""))
                ),
                "Identifiants web invalides",
            )
            login["password_set"] = False
        self.preferences.update("__pool_settings__", {"pools": config})
        return self.pool_settings()

    async def apply_pools(self, identifier="", reboot=False):
        async with self.pool_lock:
            config = self.pool_settings(False)
            result = []
            for key, entry in self.entries.items():
                if identifier and identifier != key:
                    continue
                item = {"id": key, "name": entry["device"]["name"], "status": "unmanaged"}
                override = config["overrides"].get(key, {})
                desired = override.get("pool") if override.get("mode") == "custom" else config["common"]
                if desired and override.get("mode") != "ignore":
                    try:
                        async with entry["lock"], asyncio.timeout(20):
                            await self.auto_connect(entry)
                            item["status"] = await entry["driver"].sync_pool(
                                desired, config["logins"].get(key, {})
                            )
                            if reboot and item["status"] == "restart_required":
                                await entry["driver"].command("reboot", {})
                                item["status"] = "restarting"
                    except Exception:
                        item.update(
                            status="error", error="Configuration de pool non confirmée ; vérifiez le mineur"
                        )
                result.append(item)
            if identifier and not result:
                result.append({"id": identifier, "status": "error", "error": "Mineur introuvable"})
            return result
