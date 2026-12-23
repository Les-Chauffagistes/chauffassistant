"""BOSminer and Avalon adapters. Only verified firmware commands are exposed."""

import asyncio
import copy
import hashlib
import json
import re
import struct
import time
import tomllib
from pathlib import Path

import asyncssh
import tomlkit
from aiohttp import ClientSession, ClientTimeout, CookieJar

from chauffassistant.drivers.braiins_queries import READ_CONFIG
from chauffassistant.models.errors import APIError, require
from chauffassistant.models.validation import finite
from chauffassistant.repositories.storage import atomic_write
from chauffassistant.settings import Settings


async def exchange(host, command, *, json_mode=False, port=4028):
    async with asyncio.timeout(2):
        reader, writer = await asyncio.open_connection(host, port, limit=128 * 1024 + 1)
        try:
            writer.write(json.dumps({"command": command}).encode() if json_mode else command.encode())
            await writer.drain()
            data = bytearray()
            while len(data) <= 128 * 1024:
                chunk = await reader.read(8192)
                if not chunk:
                    break
                data.extend(chunk)
                if json_mode:
                    try:
                        result = json.loads(bytes(data).rstrip(b"\x00\r\n"))
                        require(
                            result.get("STATUS")
                            and all(s.get("STATUS") in {"S", "I"} for s in result["STATUS"]),
                            "BOSminer refuse la commande",
                            502,
                        )
                        return result
                    except json.JSONDecodeError:
                        pass
            require(len(data) <= 128 * 1024, "Réponse mineur trop volumineuse", 502)
            raw = bytes(data).rstrip(b"\x00\r\n").decode()
            require(
                not json_mode and raw.startswith(("STATUS=S,", "STATUS=I,")), "Réponse Avalon invalide", 502
            )
            return raw
        finally:
            writer.close()
            await writer.wait_closed()


def field(raw, key):
    return next(
        (
            piece.split("=", 1)[1]
            for section in raw.split("|")
            for piece in section.split(",")
            if piece.startswith(key + "=")
        ),
        "",
    )


class Avalon:
    def __init__(self, host, model="Nano 3S", firmware=""):
        self.host, self.model, self.firmware, self.pending_pool = host, model, firmware, None

    def capabilities(self):
        return {
            "manage_pools": True,
            "read_hashrate": True,
            "read_power": True,
            "read_temperature": True,
            "read_fan_speed": True,
            "set_heat_mode": True,
            "reboot": True,
            "heat_levels": [
                {"id": x, "name": n, "estimated_watts": 0}
                for x, n in [("low", "Faible"), ("medium", "Moyen"), ("high", "Fort")]
            ],
        }

    async def status(self):
        summary = await exchange(self.host, "summary")
        stats = await exchange(self.host, "estats")
        fields = dict(re.findall(r"([A-Za-z][A-Za-z0-9]*)\[([^\]]*)\]", stats))
        hashrate = None
        # Canaan reports the real-time rate in GH/s via estats.
        for value, divisor in ((fields.get("GHSspd"), 1e3), (field(summary, "MHS 5s"), 1e6)):
            try:
                rate = float(value)
            except (TypeError, ValueError):
                continue
            if finite(rate) and rate >= 0:
                hashrate = rate / divisor
                break
        result = {
            "hashrate_available": hashrate is not None,
            "hashrate_ths": hashrate if hashrate is not None else 0,
            "temperature_available": True,
            "temperature": float(fields["TAvg"]),
            "fan_percent": int(fields.get("FanR", "0").strip("% ")),
            "heat_mode": {"0": "low", "1": "medium", "2": "high"}.get(fields.get("WORKMODE", "").strip(), ""),
            "tuner_status": "unknown",
            "power_available": False,
            "power_watts": 0,
            "performance_mode": "preset",
            "can_start": False,
        }
        power = fields.get("PS", "").split()
        if len(power) == 7:
            try:
                watts = int(power[6])
                if watts >= 0:
                    result.update(power_watts=watts, power_available=True)
            except ValueError:
                pass
        return result

    async def command(self, action, body):
        if action == "mining" and body.get("mode") == "stop":
            action, body = "heat-mode", {"mode": "low"}
        if action == "heat-mode":
            code = {"low": "0", "medium": "1", "high": "2"}.get(body.get("mode"))
            require(code is not None, "Niveau de chauffage invalide")
            await exchange(self.host, "ascset|0,workmode,set," + code)
        elif action == "reboot":
            await exchange(self.host, "ascset|0,reboot,0")
        else:
            raise APIError(400, "Commande non prise en charge")

    async def sync_pool(self, pool, login):
        raw = await exchange(self.host, "pools")
        section = next((s for s in raw.split("|") if field(s, "POOL") == "0"), "")
        require(field(section, "URL") and field(section, "User"), "Pool principale introuvable")
        if field(section, "URL") == pool["url"] and field(section, "User") == pool["user"]:
            if not re.search(r"(^|,)Password=", section):
                return "unchanged_password_unverified"
            if field(section, "Password") == pool.get("password", ""):
                return "unchanged"
        if self.pending_pool == pool:
            return "restart_required"
        require(login.get("username"), "Renseignez les identifiants web du Nano")
        fields = [
            login["username"],
            login.get("password", ""),
            "0",
            pool["url"],
            pool["user"],
            pool.get("password", ""),
        ]
        require(
            all(not any(c in value for c in ",|\x00\r\n") for value in fields),
            "Champ incompatible avec le protocole Nano",
        )
        result = await exchange(self.host, "setpool|" + ",".join(fields))
        require("pool 0 success set to " in result, "Écriture de pool Nano non confirmée", 502)
        self.pending_pool = copy.deepcopy(pool)
        return "restart_required"


class HostVerifier(asyncssh.SSHClient):
    """Persist the first key per LAN miner; reject any subsequent key change."""

    def __init__(self, path):
        self.path = path

    def validate_host_public_key(self, host, addr, port, key):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        content = self.path.read_bytes() if self.path.exists() else b""
        known = asyncssh.import_known_hosts(content.decode())
        trusted, _, revoked, *_ = known.match(host, addr, port)
        if key in revoked:
            return False
        if trusted:
            return key in trusted
        # A host may have an entry using another key algorithm: do not silently trust a new key.
        if any(
            line.split()[0] in {host, addr, f"[{host}]:{port}"}
            for line in content.decode().splitlines()
            if line and not line.startswith("#")
        ):
            return False
        atomic_write(self.path, content + host.encode() + b" " + key.export_public_key("openssh"))
        return True


class Braiins:
    def __init__(self, host, model, firmware, *, known_hosts=None):
        self.known_hosts = Path(known_hosts) if known_hosts is not None else Settings().ssh_known_hosts
        self.host, self.model, self.firmware = host, model, firmware
        self.authenticated, self.minimum, self.maximum = False, 0, 0
        self.http, self.ssh = None, None
        self.active_preset, self.ssh_error = "", ""
        self.last_change = None

    @property
    def modern(self):
        return self.firmware.endswith(("26.08-plus", "26.10-plus", "26.11.1-plus"))

    @property
    def controlled(self):
        return self.modern or self.firmware.endswith("22.08.1-plus")

    async def close(self):
        if self.http:
            await self.http.close()
        if self.ssh:
            self.ssh.close()
            await self.ssh.wait_closed()

    async def graph(self, query, variables=None):
        if self.http is None or self.http.closed:
            self.http = ClientSession(cookie_jar=CookieJar(unsafe=True), timeout=ClientTimeout(total=4))
        async with self.http.post(
            "http://" + self.host + "/graphql",
            json={"query": query, "variables": variables},
            allow_redirects=False,
        ) as response:
            require(response.status == 200, "Session Braiins expirée ou GraphQL inaccessible", 502)
            raw = await response.content.read(256 * 1024 + 1)
            require(len(raw) <= 256 * 1024, "Réponse GraphQL trop volumineuse", 502)
            envelope = json.loads(raw)
            if envelope.get("errors"):
                if any(e.get("extensions", {}).get("code") == "UNAUTHORIZED" for e in envelope["errors"]):
                    self.authenticated = False
                raise APIError(
                    400, "Braiins refuse la requête : authentification ou configuration à vérifier"
                )
            require(envelope.get("data"), "Réponse GraphQL invalide", 502)
            return envelope["data"]

    async def config(self):
        query = READ_CONFIG
        if self.modern:
            query = query.replace("immersionModeEnabled { default }", "").replace("immersionModeEnabled", "")
        data = (await self.graph(query))["bosminer"]
        config, metadata = data["config"], data["metadata"]
        require(config.get("__typename") == "BosminerConfig", "Configuration Braiins indisponible")
        for section in ("fanControl", "tempControl", "autotuning"):
            target, meta = config.get(section), metadata.get(section)
            if isinstance(target, dict) and isinstance(meta, dict):
                for key, value in meta.items():
                    if key.endswith("Default"):
                        if target.get(key[:-7]) is None:
                            target[key[:-7]] = value
                    elif isinstance(value, dict) and target.get(key) is None and "default" in value:
                        target[key] = value["default"]
        if self.modern and config.get("fanControl"):
            config["fanControl"]["immersionModeEnabled"] = False
        return config, metadata

    async def authenticate(self, username, password):
        require(self.controlled and username, "Firmware ou identifiants non pris en charge")
        self.authenticated = False
        if self.http:
            await self.http.close()
            self.http = None
        data = await self.graph(
            "mutation($username:String!,$password:String!){auth{login(username:$username,password:$password){__typename}}}",
            {"username": username, "password": password},
        )
        require(data["auth"]["login"].get("__typename") == "VoidResult", "Identifiants du mineur refusés")
        _, metadata = await self.config()
        limits = (metadata.get("autotuning") or {}).get("powerTarget") or {}
        require(
            isinstance(limits.get("min"), int)
            and isinstance(limits.get("max"), int)
            and 0 <= limits["min"] <= limits["max"],
            "Limites firmware indisponibles",
        )
        self.minimum, self.maximum, self.authenticated = max(1, limits["min"]), limits["max"], True
        path = self.known_hosts
        try:
            if self.ssh:
                self.ssh.close()
                await self.ssh.wait_closed()
            self.ssh = await asyncssh.connect(
                self.host,
                username=username,
                password=password,
                client_keys=[],
                # Let AsyncSSH select algorithms from the pinned keys. The
                # verifier still handles first contact and refuses changed keys.
                known_hosts=path.read_bytes() if path.exists() else b"",
                client_factory=lambda: HostVerifier(path),
                connect_timeout=4,
                login_timeout=6,
            )
            self.ssh_error = ""
        except (OSError, asyncssh.Error, TimeoutError):
            self.ssh, self.ssh_error = None, "Connexion SSH ou empreinte du mineur non confirmée"

    def capabilities(self):
        return {
            "read_hashrate": True,
            "read_power": True,
            "read_temperature": True,
            "read_fan_speed": True,
            "manage_pools": self.controlled,
            "presets": self.authenticated and self.ssh is not None,
            "authenticate": self.controlled,
            "authentication_required": self.controlled and not self.authenticated,
            "set_power_target": self.authenticated,
            "start_stop": self.authenticated,
            "set_fan_auto": self.authenticated,
            "min_power_watts": self.minimum,
            "max_power_watts": self.maximum,
        }

    async def query(self, command, optional=False):
        try:
            return await exchange(self.host, command, json_mode=True)
        except (OSError, TimeoutError, APIError, ValueError):
            if optional:
                return {}
            raise

    async def status(self):
        summary = await self.query("summary", optional=True)
        if not summary:
            await self.query("version")
            result = {"hashrate_available": False, "operating_state": "disconnected"}
        else:
            result = {
                "hashrate_available": False,
                "power_available": False,
                "power_watts": 0,
                "hashrate_ths": 0,
                "temperature_available": False,
                "temperature": 0,
                "fan_percent": 0,
                "tuner_status": "unknown",
            }
            for row in summary.get("SUMMARY", []):
                for window in ("5s", "1m", "av"):
                    for unit, divisor in [("MHS ", 1e6), ("GHS ", 1e3)]:
                        try:
                            number = float(row[unit + window])
                            require(finite(number), "Télémétrie invalide")
                            result.update(hashrate_available=True, hashrate_ths=number / divisor)
                            break
                        except (KeyError, TypeError, ValueError):
                            continue
                    if result["hashrate_available"]:
                        break
                if result["hashrate_available"]:
                    break
            require(result["hashrate_available"], "Hashrate BOSminer absent", 502)
            temps, fans, tuner, cooling = await asyncio.gather(
                *(self.query(c, optional=True) for c in ("temps", "fans", "tunerstatus", "tempctrl"))
            )
            values = [t.get("Chip", t.get("Board")) for t in temps.get("TEMPS", [])]
            values = [v for v in values if finite(v) and v > -100]
            if values:
                result.update(temperature_available=True, temperature=max(values))
            result["fan_percent"] = max((f.get("Speed") or 0 for f in fans.get("FANS", [])), default=0)
            for item in tuner.get("TUNERSTATUS", []):
                power = item.get("ApproximateMinerPowerConsumption")
                if finite(power) and power >= 0:
                    result.update(power_available=True, power_estimated=True, power_watts=int(power))
                if finite(item.get("PowerLimit")):
                    result["target_power"] = int(item["PowerLimit"])
                chains = item.get("TunerChainStatus", [])
                labels = [str(c.get("Status", "")).lower() for c in chains]
                result["tuner_status"] = (
                    "error"
                    if any("fail" in x or "error" in x for x in labels)
                    else "tuning"
                    if any(c.get("TunerRunning") for c in chains)
                    else "stable"
                    if labels and all(x in {"stable", "tuned"} or "tuning complete" in x for x in labels)
                    else "unknown"
                )
            result["fan_mode"] = {"automatic": "auto", "manual": "manual", "disabled": "disabled"}.get(
                next(iter(cooling.get("TEMPCTRL", [])), {}).get("Mode", "").lower(), "unknown"
            )
            result["operating_state"] = (
                "running" if result["hashrate_ths"] else "idle" if values else "not_ready"
            )
        result.update(performance_mode="unknown", can_start=False, preset_connection_error=self.ssh_error)
        if self.authenticated:
            try:
                config, _ = await self.config()
                tuner = config.get("autotuning") or {}
                result.update(
                    performance_mode="tuner" if tuner.get("enabled") else "preset",
                    tuner_enabled=bool(tuner.get("enabled")),
                    tuner_mode=tuner.get("mode", ""),
                    active_preset=self.active_preset,
                )
                try:
                    self.check_cooling(config)
                    result["can_start"] = tuner.get("enabled") is False or (
                        tuner.get("enabled") is True and tuner.get("mode") == "POWER_TARGET"
                    )
                except APIError as error:
                    result["start_blocked_reason"] = str(error)
            except (APIError, OSError, TimeoutError):
                result["start_blocked_reason"] = "Configuration du mineur indisponible"
        return result

    @staticmethod
    def check_cooling(config):
        fan, thermal = config.get("fanControl") or {}, config.get("tempControl") or {}
        mode = str(thermal.get("mode", "")).lower()
        require(
            fan.get("immersionModeEnabled") is False and mode in {"auto", "automatic", "manual"},
            "Configuration de refroidissement invalide",
        )
        require(
            mode != "manual" or (isinstance(fan.get("speed"), int) and 1 <= fan["speed"] <= 100),
            "Vitesse manuelle invalide",
        )

    async def remote(self, command, data=None):
        require(self.ssh and not self.ssh.is_closed(), "Connexion SSH au mineur indisponible ; reconnexion en cours", 503)
        try:
            async with asyncio.timeout(12):
                async with self.ssh.create_process(command, encoding=None) as process:
                    if data:
                        process.stdin.write(data)
                    process.stdin.write_eof()

                    async def bounded(stream):
                        out = bytearray()
                        while chunk := await stream.read(8192):
                            out.extend(chunk)
                            require(len(out) <= 256 * 1024, "Réponse SSH trop volumineuse", 502)
                        return bytes(out)

                    output, _ = await asyncio.gather(bounded(process.stdout), bounded(process.stderr))
                    await process.wait_closed()
                    require(process.exit_status == 0, "Commande SSH refusée ; vérifiez l’état du mineur", 502)
                    return output
        except (asyncssh.Error, OSError, TimeoutError) as error:
            if self.ssh:
                self.ssh.close()
            self.ssh = None
            self.ssh_error = "Connexion SSH interrompue ; reconnexion automatique en cours"
            raise APIError(503, self.ssh_error) from error

    async def command(self, action, body):
        require(self.authenticated, "Authentification du mineur requise")
        if action == "mining" and body.get("mode") == "stop":
            config = None
        else:
            config, _ = await self.config()
            self.check_cooling(config)
        if action == "power-target":
            watts = body.get("watts")
            require(
                isinstance(watts, int) and self.minimum <= watts <= self.maximum,
                "Cible hors limites du firmware",
            )
            tuner = config.get("autotuning") or {}
            require(tuner.get("enabled") is True, "Restaurez la configuration tuner")
            if tuner.get("mode") == "POWER_TARGET" and tuner.get("powerTarget") == watts:
                return
            require(
                self.last_change is None or time.monotonic() - self.last_change >= 60,
                "Attendez 60 secondes entre deux changements",
            )
            result = await self.graph(
                "mutation($input:AutotuningIn!){bosminer{config{updateAutotuning(input:$input,apply:true){__typename}}}}",
                {"input": {"mode": "POWER_TARGET", "powerTarget": watts}},
            )
            require(
                result["bosminer"]["config"]["updateAutotuning"]["__typename"] == "AutotuningOut",
                "Tuner refusé",
            )
            self.last_change, self.active_preset = time.monotonic(), ""
        elif action == "mining":
            mode = body.get("mode")
            require(mode in {"start", "stop"}, "Mode de minage invalide")
            if mode == "start":
                tuner = config.get("autotuning") or {}
                require(
                    tuner.get("enabled") is False
                    or (tuner.get("enabled") is True and tuner.get("mode") == "POWER_TARGET"),
                    "Tuner Power Target requis avant lancement",
                )
            if self.modern:
                method = "PauseMining" if mode == "stop" else "ResumeMining"
                async with self.http.post(
                    "http://" + self.host + "/braiins.boser.web.ActionsService/" + method,
                    data=b"\0" * 5,
                    headers={"Content-Type": "application/grpc-web+proto", "X-Grpc-Web": "1"},
                    allow_redirects=False,
                ) as response:
                    require(response.status == 200, "Pause/reprise inaccessible", 502)
                    raw = await response.content.read(65537)
                    require(len(raw) <= 65536, "Réponse gRPC invalide", 502)
                    grpc_status = response.headers.get("grpc-status")
                    index = 0
                    while index + 5 <= len(raw):
                        flag, size = raw[index], struct.unpack("!I", raw[index + 1 : index + 5])[0]
                        index += 5
                        require(index + size <= len(raw), "Réponse gRPC tronquée", 502)
                        if flag & 128:
                            for line in raw[index : index + size].decode().splitlines():
                                if line.lower().startswith("grpc-status:"):
                                    grpc_status = line.split(":", 1)[1].strip()
                        index += size
                    require(index == len(raw) and grpc_status == "0", "Pause/reprise non confirmée", 502)
            else:
                result = await self.graph("mutation{bosminer{" + mode + "{__typename}}}")
                require(result["bosminer"][mode]["__typename"] == "VoidResult", "Commande de minage refusée")
        elif action == "fan":
            require(
                body.get("mode") == "auto", "Seul le retour en ventilation automatique est pris en charge"
            )
            result = await self.graph(
                "mutation{bosminer{config{updateTempAndFans(input:{mode:AUTO},apply:false){__typename}}}}"
            )
            require(
                result["bosminer"]["config"]["updateTempAndFans"]["__typename"] == "TempAndFansOut",
                "Ventilation automatique refusée",
            )
        elif action == "preset":
            await self.apply_preset(body.get("id", ""))
        elif action == "performance-mode":
            require(body.get("mode") == "tuner", "Sélectionnez un preset pour le mode preset")
            if not config.get("autotuning", {}).get("enabled"):
                await self.apply_preset("chauff-tuner-restore", internal=True)
            self.active_preset = ""
        else:
            raise APIError(400, "Commande non prise en charge")

    @staticmethod
    def preset_id(identifier, internal=False):
        require(
            isinstance(identifier, str)
            and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", identifier)
            and (internal or not identifier.startswith("chauff-")),
            "Identifiant preset invalide",
        )
        return identifier

    async def current(self):
        raw = await self.remote("cat /etc/bosminer.toml")
        return tomllib.loads(raw.decode()), raw

    @staticmethod
    def validate_preset(candidate, current):
        require(
            candidate.get("format", {}).get("model")
            and candidate["format"]["model"] == current.get("format", {}).get("model"),
            "Modèle incompatible ou absent",
        )
        temp, fan = candidate.get("temp_control", {}), candidate.get("fan_control", {})
        active = current.get("temp_control", {})
        require(
            not fan.get("immersion_mode") and not fan.get("immersion_mode_enabled"),
            "Immersion interdite pour ce contrôle",
        )
        require(temp.get("mode", "") in {"", "auto", "manual"}, "Mode de refroidissement invalide")
        require(
            temp.get("mode") != "manual" or (isinstance(fan.get("speed"), int) and 1 <= fan["speed"] <= 100),
            "Ventilation manuelle requise",
        )
        require(
            finite(temp.get("hot_temp"))
            and finite(temp.get("dangerous_temp"))
            and 0 < temp["hot_temp"] < temp["dangerous_temp"],
            "Seuils thermiques incohérents",
        )
        require(
            finite(active.get("hot_temp"))
            and finite(active.get("dangerous_temp"))
            and 0 < temp["hot_temp"] <= active["hot_temp"]
            and temp["dangerous_temp"] <= active["dangerous_temp"],
            "Le preset relâche les protections actives",
        )

    async def resolve_preset(self, document):
        config, metadata = await self.config()
        result = copy.deepcopy(document)
        for section, target, mapping in [
            (
                "tempControl",
                "temp_control",
                {
                    "mode": "mode",
                    "targetTemp": "target_temp",
                    "hotTemp": "hot_temp",
                    "dangerousTemp": "dangerous_temp",
                },
            ),
            (
                "fanControl",
                "fan_control",
                {"minFans": "min_fans", "speed": "speed", "immersionModeEnabled": "immersion_mode"},
            ),
        ]:
            values = result.setdefault(target, {})
            for key, field_name in mapping.items():
                value = (config.get(section) or {}).get(key)
                default = (metadata.get(section) or {}).get(key)
                if isinstance(default, dict):
                    default = default.get("default")
                if field_name not in values and value is not None:
                    values[field_name] = value.lower() if key == "mode" and isinstance(value, str) else value
                elif field_name not in values and default is not None:
                    values[field_name] = default
        return result

    async def presets(self):
        current, _ = await self.current()
        current = await self.resolve_preset(current)
        files = (
            (
                await self.remote(
                    'for f in /etc/bosminer.toml.*; do if [ -f "$f" ]; then printf \'%s\\n\' "$f"; fi; done'
                )
            )
            .decode()
            .splitlines()
        )
        result = []
        for file in files[:128]:
            identifier = file.removeprefix("/etc/bosminer.toml.")
            if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", identifier) or identifier.startswith("chauff-"):
                continue
            try:
                document = tomllib.loads((await self.remote("cat /etc/bosminer.toml." + identifier)).decode())
                self.validate_preset(await self.resolve_preset(document), current)
                error = ""
            except (APIError, ValueError) as problem:
                error, document = str(problem), {}
            result.append(
                {
                    "id": identifier,
                    "name": identifier,
                    "model": document.get("format", {}).get("model", ""),
                    "tuner_enabled": bool(document.get("autotuning", {}).get("enabled")),
                    "target_power": document.get("autotuning", {}).get("power_target", 0),
                    "applicable": not error,
                    "blocked_reason": error,
                }
            )
        return result

    async def create_preset(self, identifier, content=None):
        self.preset_id(identifier)
        current, raw = await self.current()
        if content is not None:
            require(
                isinstance(content, str) and len(content.encode()) <= 128 * 1024,
                "Configuration trop volumineuse",
            )
            document = tomllib.loads(content)
            self.validate_preset(await self.resolve_preset(document), await self.resolve_preset(current))
            raw = content.encode()
        await self.remote(
            "set -eu; test ! -e /etc/bosminer.toml."
            + identifier
            + "; umask 077; cat > /etc/bosminer.toml.chauff-upload; ln /etc/bosminer.toml.chauff-upload /etc/bosminer.toml."
            + identifier
            + "; rm /etc/bosminer.toml.chauff-upload",
            raw,
        )

    async def delete_preset(self, identifier):
        self.preset_id(identifier)
        require(identifier != self.active_preset, "Le preset actif ne peut pas être supprimé", 409)
        path = "/etc/bosminer.toml." + identifier
        removed = await self.remote(f"set -eu; if [ -f {path} ]; then rm -- {path}; printf deleted; fi")
        require(removed == b"deleted", "Preset introuvable", 404)

    async def apply_preset(self, identifier, internal=False, *, edit=None):
        self.preset_id(identifier, internal)
        current, current_raw = await self.current()
        saved = await self.remote("cat /etc/bosminer.toml." + identifier)
        if edit is not None:
            expected, raw = edit
            require(saved == expected, "Le preset a changé : rechargez avant de modifier", 409)
        else:
            raw = saved
        document = tomllib.loads(raw.decode())
        self.validate_preset(await self.resolve_preset(document), await self.resolve_preset(current))
        require(
            self.last_change is None or time.monotonic() - self.last_change >= 60,
            "Attendez 60 secondes entre deux changements",
        )
        if raw == current_raw and edit is None:
            self.active_preset = identifier
            return
        # Retain active pool credentials and fan supervision while changing thermal settings.
        candidate = tomlkit.parse(raw.decode())
        if "group" in current:
            candidate["group"] = current["group"]
        else:
            candidate.pop("group", None)
        fan = candidate.setdefault("fan_control", {})
        if "min_fans" in current.get("fan_control", {}):
            fan["min_fans"] = current["fan_control"]["min_fans"]
        else:
            fan.pop("min_fans", None)
        init = "/etc/init.d/S99bosminer" if self.modern else "/etc/init.d/bosminer"
        verify = f"test \"$(sha256sum /etc/bosminer.toml | cut -d' ' -f1)\" = '{hashlib.sha256(current_raw).hexdigest()}'; test \"$(sha256sum /etc/bosminer.toml.{identifier} | cut -d' ' -f1)\" = '{hashlib.sha256(saved).hexdigest()}'; "
        if edit is not None:
            verify += (
                "test \"$(sha256sum /etc/bosminer.toml.chauff-editor | cut -d' ' -f1)\" = "
                f"'{hashlib.sha256(raw).hexdigest()}'; "
            )
        restore = (
            "cp /etc/bosminer.toml /etc/bosminer.toml.chauff-tuner-restore; chmod 600 /etc/bosminer.toml.chauff-tuner-restore; "
            if current.get("autotuning", {}).get("enabled") and identifier != "chauff-tuner-restore"
            else ""
        )
        publish = f" || ! mv /etc/bosminer.toml.chauff-editor /etc/bosminer.toml.{identifier}" if edit else ""
        command = (
            "set -eu; "
            + verify
            + "cp /etc/bosminer.toml /etc/bosminer.toml.chauff-backup; chmod 600 /etc/bosminer.toml.chauff-backup; "
            + restore
            + "umask 077; cat > /etc/bosminer.toml.chauff-pending; mv /etc/bosminer.toml.chauff-pending /etc/bosminer.toml; if ! "
            + init
            + " restart"
            + publish
            + "; then cp /etc/bosminer.toml.chauff-backup /etc/bosminer.toml; "
            + init
            + " stop; exit 1; fi"
        )
        await self.remote(command, tomlkit.dumps(candidate).encode())
        self.last_change, self.active_preset = time.monotonic(), identifier

    async def editor(self, identifier=""):
        if identifier:
            self.preset_id(identifier)
        metadata = (
            await self.graph(
                "query{bosminer{metadata{hashChain{indexNames frequency{min max} voltage{min max}}}}}"
            )
        )["bosminer"]["metadata"]["hashChain"]
        require(
            metadata
            and metadata.get("indexNames")
            and all(
                finite(metadata.get(k, {}).get(bound))
                for k in ("frequency", "voltage")
                for bound in ("min", "max")
            ),
            "Limites électriques indisponibles",
        )
        raw = await self.remote("cat /etc/bosminer.toml" + ("." + identifier if identifier else ""))
        document = tomllib.loads(raw.decode())
        global_config, tuner, fan = (
            document.get("hash_chain_global", {}),
            document.get("autotuning", {}),
            document.get("fan_control", {}),
        )
        # BOSer may return fanControl: null and provide only the firmware default.
        if fan.get("speed") is None:
            fan = (await self.resolve_preset(document))["fan_control"]
        return {
            "id": identifier,
            "revision": hashlib.sha256(raw).hexdigest(),
            "frequency_mhz": global_config.get("frequency", 0),
            "voltage": global_config.get("voltage", 0),
            "fan_percent": fan.get("speed") or 0,
            "tuner_enabled": bool(tuner.get("enabled")),
            "power_target": tuner.get("power_target", 0),
            "frequency_min": metadata["frequency"]["min"],
            "frequency_max": metadata["frequency"]["max"],
            "voltage_min": metadata["voltage"]["min"],
            "voltage_max": metadata["voltage"]["max"],
            "boards": metadata["indexNames"],
            "enabled_boards": [
                b
                for b in metadata["indexNames"]
                if document.get("hash_chain", {}).get(b, {}).get("enabled", True)
            ],
        }

    async def save_editor(self, edit):
        identifier = self.preset_id(edit.get("id"))
        limits = await self.editor(identifier if edit.get("revision") else "")
        require(
            not edit.get("revision") or edit["revision"] == limits["revision"],
            "Le preset a changé : rechargez avant de modifier",
            409,
        )
        require(
            finite(edit.get("fan_percent")) and 1 <= edit["fan_percent"] <= 100,
            "Ventilation requise : 1–100 %",
        )
        selected = edit.get("enabled_boards", [])
        require(
            isinstance(selected, list)
            and len(set(selected)) == len(selected)
            and set(selected) <= set(limits["boards"]),
            "Hashboard invalide",
        )
        if edit.get("tuner_enabled"):
            require(
                isinstance(edit.get("power_target"), int)
                and self.minimum <= edit["power_target"] <= self.maximum,
                "Puissance hors limites",
            )
        else:
            require(
                finite(edit.get("frequency_mhz"))
                and limits["frequency_min"] <= edit["frequency_mhz"] <= limits["frequency_max"]
                and finite(edit.get("voltage"))
                and limits["voltage_min"] <= edit["voltage"] <= limits["voltage_max"],
                "Fréquence ou tension hors limites",
            )
        current, _ = await self.current()
        current = await self.resolve_preset(current)
        path = "/etc/bosminer.toml" + ("." + identifier if edit.get("revision") else "")
        raw = await self.remote("cat " + path)
        require(
            hashlib.sha256(raw).hexdigest() == limits["revision"], "Configuration modifiée entre-temps", 409
        )
        document = tomlkit.parse(raw.decode())
        global_config = document.setdefault("hash_chain_global", {})
        for key, value in [("frequency", edit.get("frequency_mhz")), ("voltage", edit.get("voltage"))]:
            if edit.get("tuner_enabled"):
                global_config.pop(key, None)
            else:
                global_config[key] = value
        chains = document.setdefault("hash_chain", {})
        for board in limits["boards"]:
            chain = chains.setdefault(board, {})
            chain["enabled"] = board in selected
            chain.pop("frequency", None)
            chain.pop("voltage", None)
        tuner = document.setdefault("autotuning", {})
        tuner["enabled"] = bool(edit.get("tuner_enabled"))
        if tuner["enabled"]:
            tuner.update(mode="power_target", power_target=edit["power_target"])
        else:
            # BOSminer validates the target even when tuning is disabled.
            tuner.pop("power_target", None)
            tuner.pop("mode", None)
        fan = document.setdefault("fan_control", {})
        fan.update(speed=edit["fan_percent"], min_fans=current.get("fan_control", {}).get("min_fans", 1))
        fan.pop("immersion_mode", None)
        fan.pop("immersion_mode_enabled", None)
        thermal = document.setdefault("temp_control", {})
        thermal["mode"] = "manual"
        for key in ("hot_temp", "dangerous_temp", "target_temp"):
            value = current.get("temp_control", {}).get(key)
            if value is not None:
                thermal[key] = min(thermal.get(key, value), value)
        updated = tomlkit.dumps(document).encode()
        self.validate_preset(tomllib.loads(updated.decode()), current)
        destination = "/etc/bosminer.toml." + identifier
        editing = bool(edit.get("revision"))
        if editing and updated == raw:
            return
        guard = (
            f"test \"$(sha256sum {destination} | cut -d' ' -f1)\" = '{hashlib.sha256(raw).hexdigest()}'"
            if editing
            else "test ! -e " + destination
        )
        active = editing and identifier == self.active_preset
        running = active and (await self.status()).get("operating_state") == "running"
        stage = "set -eu; " + guard + "; umask 077; cat > /etc/bosminer.toml.chauff-editor"
        if running:
            await self.remote(stage, updated)
            await self.apply_preset(identifier, edit=(raw, updated))
            return
        publish = (
            "mv /etc/bosminer.toml.chauff-editor " + destination
            if editing
            else "ln /etc/bosminer.toml.chauff-editor "
            + destination
            + "; rm /etc/bosminer.toml.chauff-editor"
        )
        await self.remote(stage + "; " + publish, updated)
        if active:
            self.active_preset = ""

    async def sync_pool(self, pool, login):
        query = "query{bosminer{config{__typename ... on BosminerConfig{groups{id pools{id enabled url user password}}}}}}"
        config = (await self.graph(query))["bosminer"]["config"]
        require(
            config.get("__typename") == "BosminerConfig" and config.get("groups"),
            "Groupe de pools absent",
        )
        group = config["groups"][0]
        pools = group.get("pools")
        require(isinstance(pools, list), "Liste des pools indisponible")
        primary = next((p for p in pools if p.get("enabled")), pools[0] if pools else None)

        def matches(p):
            return (
                p.get("enabled")
                and p.get("url") == pool["url"]
                and p.get("user") == pool["user"]
                and p.get("password", "") == pool.get("password", "")
            )

        if primary is not None and matches(primary):
            return "unchanged"
        variables = {
            "group": group["id"],
            "url": pool["url"],
            "user": pool["user"],
            "password": pool.get("password", ""),
        }
        if primary is None:
            mutation = """
                mutation($group:ID!, $url:String!, $user:String!, $password:String!) {
                  bosminer { config { group(id:$group) { ... on GroupConfigurator {
                    addPool(enabled:true, url:$url, user:$user, password:$password) { __typename }
                  } } } }
                }
            """
            result = await self.graph(mutation, variables)
            change = result["bosminer"]["config"]["group"]["addPool"]
        else:
            variables["pool"] = primary["id"]
            mutation = """
                mutation($group:ID!, $pool:ID!, $url:String!, $user:String!, $password:String!) {
                  bosminer { config { group(id:$group) { ... on GroupConfigurator {
                    pool(id:$pool) { ... on PoolConfigurator {
                      update(enabled:true, url:$url, user:$user, password:$password) { __typename }
                    } }
                  } } } }
                }
            """
            result = await self.graph(mutation, variables)
            change = result["bosminer"]["config"]["group"]["pool"]["update"]
        require(change["__typename"] == "PoolConfig", "Pool refusée")
        groups = (await self.graph(query))["bosminer"]["config"]["groups"]
        confirmed = next((g["pools"] for g in groups if g["id"] == group["id"]), [])
        require(
            any((primary is None or p["id"] == primary["id"]) and matches(p) for p in confirmed),
            "Pool relue différente de la demande",
            502,
        )
        return "applied"
