"""AxeOS REST adapter (ESP-Miner 2.15 API); no voltage/frequency changes."""

import json

from aiohttp import ClientError, ClientSession, ClientTimeout

from chauffassistant.models.errors import APIError, require
from chauffassistant.models.validation import finite


class AxeOS:
    def __init__(self, host, info):
        self.host = host
        self.model = "Bitaxe " + info["ASICModel"]
        self.firmware = info["version"]
        self.pause_supported = isinstance(info.get("miningPaused"), bool)

    @staticmethod
    async def request(host, path="/api/system/info", *, method="GET", body=None):
        try:
            async with ClientSession(timeout=ClientTimeout(total=2), trust_env=False) as session:
                async with session.request(
                    method, f"http://{host}{path}", json=body, allow_redirects=False
                ) as response:
                    require(response.status == 200, "AxeOS refuse la requête", 502)
                    raw = bytearray()
                    async for chunk in response.content.iter_chunked(8192):
                        raw.extend(chunk)
                        require(len(raw) <= 128 * 1024, "Réponse AxeOS trop volumineuse", 502)
                    return json.loads(raw) if method == "GET" else None
        except ClientError as error:
            raise APIError(503, "AxeOS indisponible") from error

    @staticmethod
    def validate(info):
        require(
            isinstance(info, dict)
            and isinstance(info.get("ASICModel"), str)
            and info["ASICModel"].startswith("BM")
            and isinstance(info.get("version"), str)
            and isinstance(info.get("boardVersion"), str)
            and finite(info.get("hashRate"))
            and finite(info.get("temp")),
            "Appareil AxeOS non reconnu",
            502,
        )
        return info

    def capabilities(self):
        return {
            "read_hashrate": True,
            "read_power": True,
            "read_temperature": True,
            "read_fan_speed": True,
            "manage_pools": False,
            "presets": False,
            "authenticate": False,
            "authentication_required": False,
            "start_stop": self.pause_supported,
            "set_fan_auto": True,
            "set_power_target": False,
            "set_heat_mode": False,
            "reboot": True,
        }

    async def status(self):
        info = self.validate(await self.request(self.host))
        fault = bool(info.get("overheat_mode")) or bool(info.get("power_fault"))
        cooling = finite(info.get("fanrpm")) and info["fanrpm"] > 0
        auto = info.get("autofanspeed") == 1
        return {
            "hashrate_available": True,
            "hashrate_ths": max(0, info["hashRate"]) / 1000,
            "temperature_available": True,
            "temperature": info["temp"],
            "power_available": finite(info.get("power")) and info["power"] >= 0,
            "power_watts": info["power"] if finite(info.get("power")) else 0,
            "power_estimated": False,
            "fan_percent": info.get("fanspeed", 0),
            "fan_mode": "auto" if auto else "manual",
            "fan_auto_verified": auto,
            "performance_mode": "unknown",
            "tuner_status": "unknown",
            "operating_state": "fault" if fault else "paused" if info.get("miningPaused") else "running",
            "can_start": self.pause_supported and not fault and cooling,
            "start_blocked_reason": "Vérifiez le refroidissement et les défauts AxeOS"
            if fault or not cooling
            else "",
        }

    async def command(self, action, body):
        if action == "mining":
            mode = body.get("mode")
            require(self.pause_supported and mode in {"start", "stop"}, "Pause/reprise AxeOS indisponible")
            if mode == "start":
                require((await self.status())["can_start"], "Démarrage bloqué : vérifiez AxeOS")
            await self.request(
                self.host, "/api/system/" + ("resume" if mode == "start" else "pause"), method="POST"
            )
        elif action == "fan":
            require(body.get("mode") == "auto", "Seule la ventilation automatique est proposée")
            await self.request(self.host, "/api/system", method="PATCH", body={"autofanspeed": 1})
        elif action == "reboot":
            await self.request(self.host, "/api/system/restart", method="POST")
        else:
            raise APIError(400, "Commande AxeOS non prise en charge")
