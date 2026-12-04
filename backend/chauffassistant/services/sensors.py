"""Zigbee USB process lifecycle and normalized, timestamped sensor measurements."""

import copy
import re
from datetime import datetime, timezone
from pathlib import Path

from chauffassistant.drivers.zigbee import ZigbeeBridge
from chauffassistant.models.errors import require
from chauffassistant.models.protocol import instant, now, stamp
from chauffassistant.models.validation import finite
from chauffassistant.repositories.storage import read_json, write_json
from chauffassistant.settings import Settings


def candidate(path):
    name = path.name.lower()
    specs = [
        ("zbdongle-e", "SONOFF ZBDongle-E", "ember", 115200, False),
        ("v2", "SONOFF ZBDongle-E", "ember", 115200, False),
        ("dongle_plus", "SONOFF ZBDongle-P", "zstack", 115200, False),
        ("zbdongle-p", "SONOFF ZBDongle-P", "zstack", 115200, False),
        ("zbt-2", "Home Assistant Connect ZBT-2", "ember", 460800, True),
        ("skyconnect", "Home Assistant SkyConnect", "ember", 115200, True),
        ("zbt-1", "Home Assistant Connect ZBT-1", "ember", 115200, True),
        ("conbee_iii", "ConBee III", "deconz", 115200, False),
        ("conbee_ii", "ConBee II", "deconz", 38400, False),
        ("slzb-07p7", "SMLIGHT zStack USB", "zstack", 115200, False),
        ("slzb-06_", "SMLIGHT zStack USB", "zstack", 115200, False),
        ("slzb-07mg24", "SMLIGHT Ember USB", "ember", 115200, True),
        ("slzb-07_", "SMLIGHT Ember USB", "ember", 115200, True),
        ("slzb-06m", "SMLIGHT Ember USB", "ember", 115200, False),
    ]
    for token, label, adapter, baud, flow in specs:
        if token in name:
            return {"port": str(path), "name": label, "adapter": adapter, "baud_rate": baud, "rtscts": flow}
    return None


def properties(exposes):
    result = set()
    for expose in exposes:
        if expose.get("property"):
            result.add(expose["property"])
        result |= properties(expose.get("features", []))
    return result


class Sensors:
    def __init__(self, directory, stale_after=900, *, settings=None, bridge=None):
        self.settings = settings or Settings()
        self.directory = Path(directory)
        serial = self.settings.zigbee_serial_port
        default = {
            "mode": "manual" if serial else "auto",
            "port": serial,
            "adapter": self.settings.zigbee_adapter,
            "baud_rate": self.settings.zigbee_baud_rate,
            "rtscts": self.settings.zigbee_rtscts,
            "transmit_power": None,
            "disable_led": False,
            "channel": self.settings.zigbee_channel,
        }
        self.config = default | read_json(self.directory / "coordinator.json", {})
        network = read_json(self.directory / "network.json", {})
        if network.get("channelList"):
            require(len(network["channelList"]) == 1, "Canal réseau sauvegardé invalide")
            self.config["channel"] = network["channelList"][0]
        self.validate(self.config)
        self.active, self.devices, self.pending = {}, {}, {}
        self.connected, self.permit_join = False, False
        self.error, self.notice, self.firmware = "", "", ""
        self.stale_after = stale_after
        self.subscribers = set()
        self.bridge = bridge or ZigbeeBridge(
            self.settings, self.directory, self.resolve, self.frame, self.started, self.stopped
        )

    @staticmethod
    def validate(config):
        require(
            not config.keys()
            - {"mode", "port", "adapter", "baud_rate", "rtscts", "transmit_power", "disable_led", "channel"}
        )
        require(config.get("mode") in {"auto", "manual"}, "Mode de sélection invalide")
        require(
            config["mode"] != "manual"
            or re.fullmatch(
                r"(?:/dev/(tty(?:USB|ACM)[0-9]+|serial/by-id/[^/\x00\r\n]+)|COM[1-9][0-9]{0,3})", config.get("port", "")
            ),
            "Port USB invalide",
        )
        require(
            config.get("adapter") in {"ember", "zstack", "deconz"}
            and config.get("baud_rate") in {38400, 57600, 115200, 230400, 460800},
            "Pilote ou débit série invalide",
        )
        require(
            isinstance(config.get("channel"), int) and 11 <= config["channel"] <= 26, "Canal Zigbee : 11 à 26"
        )
        require(
            config.get("transmit_power") is None
            or (isinstance(config["transmit_power"], int) and -20 <= config["transmit_power"] <= 20),
            "Puissance radio invalide",
        )
        require(
            config["adapter"] != "deconz"
            or (config.get("transmit_power") is None and not config.get("disable_led")),
            "Options non configurables avec deCONZ",
        )
        require(
            not config.get("disable_led") or config["adapter"] == "zstack",
            "Désactivation LED disponible uniquement avec zStack",
        )

    def candidates(self):
        found, seen = [], set()
        for path in sorted(Path("/dev/serial/by-id").glob("*")):
            target = path.resolve()
            item = candidate(path)
            if item and target not in seen:
                found.append(item)
                seen.add(target)
        return found

    def resolve(self):
        config = dict(self.config)
        if config["mode"] == "auto":
            candidates = self.candidates()
            require(
                len(candidates) == 1,
                "Aucun coordinateur USB reconnu"
                if not candidates
                else "Plusieurs coordinateurs reconnus : sélectionnez un port",
                503,
            )
            config.update({k: v for k, v in candidates[0].items() if k != "name"})
            if config["adapter"] == "deconz":
                config["transmit_power"] = None
            if config["adapter"] != "zstack":
                config["disable_led"] = False
        return config

    def coordinator(self):
        view = {
            "config": self.config,
            "active": self.active or self.config,
            "candidates": self.candidates(),
            "network_initialized": (self.directory / "network.json").exists(),
        }
        try:
            view["active"] = self.active or self.resolve()
        except Exception as error:
            view["detection_error"] = str(error)
        return view

    async def save_coordinator(self, config):
        self.validate(config)
        network = read_json(self.directory / "network.json", {})
        if network.get("channelList"):
            require(config["channel"] == network["channelList"][0], "Canal verrouillé par le réseau existant")
        write_json(self.directory / "coordinator.json", config)
        self.config = copy.deepcopy(config)
        await self.bridge.restart()
        return self.coordinator()

    def notify(self):
        for subscriber in self.subscribers:
            subscriber.set()

    def frame(self, event):
        kind = event.get("type")
        if kind == "status":
            self.connected = event.get("state") == "online"
            self.error = event.get("error", "")
            self.firmware = event.get("firmware") or self.firmware
            if not self.connected:
                self.permit_join = False
        elif kind == "notice":
            self.notice = event.get("message", "")
        elif kind == "join":
            self.permit_join = bool(event.get("permitted"))
        elif kind == "inventory":
            inventory = event.get("devices", [])
            if not isinstance(inventory, list) or len(inventory) > 512:
                return
            devices = {}
            for item in inventory:
                definition = item.get("definition") or {}
                props = properties(definition.get("exposes", []))
                if (
                    item.get("type") == "Coordinator"
                    or not item.get("ieee_address")
                    or not item.get("friendly_name")
                    or not props & {"temperature", "power"}
                ):
                    continue
                identifier = "zigbee-" + item["ieee_address"]
                sensor = self.devices.get(
                    identifier,
                    {
                        "id": identifier,
                        "created_at": stamp(),
                        "last_seen": "",
                        "temperature": None,
                        "humidity": None,
                        "battery": None,
                        "linkquality": None,
                        "power": None,
                        "energy": None,
                        "voltage": None,
                        "current": None,
                        "_available": True,
                    },
                )
                sensor.update(
                    name=item["friendly_name"],
                    friendly_name=item["friendly_name"],
                    type="temperature_sensor" if "temperature" in props else "power_sensor",
                    manufacturer=definition.get("vendor", ""),
                    model=definition.get("model", ""),
                    driver="zigbee-direct",
                    switchable=definition.get("model") == "S60ZBTPF",
                    updated_at=stamp(),
                )
                devices[identifier] = sensor
                availability = self.pending.pop(item["friendly_name"] + "/availability", None)
                if availability:
                    sensor["_available"] = availability.get("payload", {}).get("state") != "offline"
                if item["friendly_name"] in self.pending:
                    self.apply(sensor, self.pending.pop(item["friendly_name"]))
            self.devices = devices
        elif kind == "state":
            name = event.get("name", "")
            sensor = next(
                (
                    s
                    for s in self.devices.values()
                    if s["friendly_name"] == name.removesuffix("/availability")
                ),
                None,
            )
            if sensor:
                if name.endswith("/availability"):
                    sensor["_available"] = event.get("payload", {}).get("state") != "offline"
                else:
                    self.apply(sensor, event)
            elif len(self.pending) < 256:
                self.pending[name] = event
        self.notify()

    def apply(self, sensor, event):
        payload = event.get("payload") or {}
        if not isinstance(payload, dict):
            return
        for key in (
            "temperature",
            "humidity",
            "battery",
            "linkquality",
            "power",
            "energy",
            "voltage",
            "current",
        ):
            if finite(payload.get(key)):
                sensor[key] = payload[key]
        if sensor["switchable"] and payload.get("state") in {"ON", "OFF"}:
            sensor["relay_state"] = payload["state"]
        if finite(payload.get("temperature")) or (
            sensor["type"] == "power_sensor"
            and (finite(payload.get("power")) or finite(payload.get("energy")))
        ):
            seen = payload.get("last_seen")
            try:
                observed = (
                    instant(seen)
                    if isinstance(seen, str)
                    else datetime.fromtimestamp(seen / 1000 if seen > 1e12 else seen, timezone.utc)
                    if finite(seen) and seen > 0
                    else None
                )
            except (ValueError, OverflowError):
                observed = None
            if observed is None and not event.get("retained"):
                observed = now()
            if (
                observed
                and (observed - now()).total_seconds() <= 300
                and (not sensor["last_seen"] or observed > instant(sensor["last_seen"]))
            ):
                sensor["last_seen"] = stamp(observed)
        sensor["updated_at"] = stamp()

    def list(self, at=None):
        at = at or now()
        result = []
        for sensor in self.devices.values():
            state = "waiting"
            if not self.connected or not sensor["_available"]:
                state = "offline"
            elif sensor["last_seen"]:
                state = (
                    "online"
                    if (at - instant(sensor["last_seen"])).total_seconds() <= self.stale_after
                    else "stale"
                )
            result.append(
                {k: v for k, v in sensor.items() if not k.startswith("_")}
                | {"state": state, "online": state == "online"}
            )
        return sorted(result, key=lambda s: s["id"])

    def status(self):
        return {
            "connected": self.connected,
            "state": "online" if self.connected else "offline",
            "transport": "usb",
            "adapter": self.active.get("adapter", self.config["adapter"]),
            "permit_join": self.permit_join,
            "sensor_count": len(self.devices),
            "error": self.error,
            "notice": self.notice,
            "firmware": self.firmware,
        }

    async def command(self, command):
        require(self.connected, "Coordinateur USB non connecté", 503)
        await self.bridge.command(command)

    async def permit(self, seconds):
        require(isinstance(seconds, int) and 0 <= seconds <= 254, "Durée d’appairage : 0–254 secondes")
        await self.command({"command": "permit_join", "seconds": seconds})
        return {"ok": True}

    async def rename(self, identifier, name):
        require(identifier in self.devices, "Capteur inconnu", 404)
        require(isinstance(name, str), "Nom invalide")
        name = name.strip()
        require(0 < len(name) <= 80 and not any(c in name for c in "\r\n/\\+#"), "Nom invalide")
        await self.command({"command": "rename", "ieee": identifier.removeprefix("zigbee-"), "name": name})
        return {"ok": True}

    async def remove(self, identifier):
        require(identifier in self.devices, "Capteur inconnu", 404)
        await self.command({"command": "remove", "ieee": identifier.removeprefix("zigbee-")})
        self.devices.pop(identifier, None)
        self.notify()
        return {"ok": True}

    async def switch(self, identifier, state):
        sensor = self.devices.get(identifier)
        require(sensor, "Capteur inconnu", 404)
        require(state in {"ON", "OFF"} and sensor["switchable"], "Prise ou état invalide")
        await self.command({"command": "switch", "ieee": identifier.removeprefix("zigbee-"), "state": state})
        return {"state": state}

    def started(self, config):
        self.active = config

    def stopped(self, error):
        self.error = error or self.error
        self.connected, self.permit_join = False, False
        self.notify()

    async def run(self):
        await self.bridge.run()
