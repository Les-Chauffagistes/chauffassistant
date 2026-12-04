"""Compose the dedicated coordinator with bounded, read-only external providers."""

import asyncio
import copy
import secrets

from chauffassistant.drivers.sensor_providers import provider
from chauffassistant.models.errors import APIError, require
from chauffassistant.models.protocol import instant
from chauffassistant.models.sensor_sources import (
    MAX_DEVICES,
    SECRET_FIELDS,
    reading_state,
    sensor_id,
    validate,
)
from chauffassistant.repositories.storage import EncryptedSettings
from chauffassistant.services.mqtt_broker import TOPIC, USERNAME, SensorBroker
from chauffassistant.services.sensors import Sensors


class SensorManager(Sensors):
    def __init__(self, directory, stale_after=900, **kwargs):
        super().__init__(directory, stale_after, **kwargs)
        self.source_store = EncryptedSettings(self.directory / "sources")
        self.sources = self.source_store.get("sources").get("items", {})
        dedicated = self.source_store.get("dedicated")
        self.dedicated_enabled = dedicated.get("enabled", True)
        self.mqtt = {"enabled": False, "port": 1883, "password": ""} | dedicated.get("mqtt", {})
        self.mqtt_broker = None
        self.mqtt_error = ""
        self.readings, self.connections, self.errors = {}, {}, {}
        self.jobs, self.usb_task = {}, None
        self.running = False
        self.source_lock = asyncio.Lock()

    def public_source(self, identifier):
        c = self.sources[identifier]
        view = {k: copy.deepcopy(v) for k, v in c.items() if k not in SECRET_FIELDS | {"catalog"}}
        view.update(
            id=identifier,
            mode="existing",
            connected=self.connections.get(identifier, False),
            error=self.errors.get(identifier, ""),
            sensor_count=len(self.readings.get(identifier, {})),
        )
        for key in SECRET_FIELDS:
            view[key + "_set"] = bool(c.get(key))
        return view

    def source_status(self):
        return {
            "dedicated": {"mode": "dedicated", "enabled": self.dedicated_enabled, **super().status(), "mqtt": self.mqtt_status()},
            "sources": [self.public_source(key) for key in self.sources],
        }

    def prepare(self, body, identifier=None):
        require(isinstance(body, dict), "Source invalide")
        require(identifier is None or identifier in self.sources, "Source inconnue", 404)
        require("catalog" not in body, "Champ interne non modifiable")
        previous = self.sources.get(identifier, {})
        data = copy.deepcopy(previous) | copy.deepcopy(body)
        data.pop("id", None)
        for key in SECRET_FIELDS:
            if not body.get(key):
                data[key] = previous.get(key, "")
        if body.get("clear_credentials") is True:
            data.update({key: body.get(key, "") for key in ("password", "token", "username")})
        data.pop("clear_credentials", None)
        data["imports"], data["aliases"] = previous.get("imports", []), previous.get("aliases", {})
        return validate(data)

    async def save_source(self, body, identifier=None):
        async with self.source_lock:
            require(identifier is not None or len(self.sources) < 8, "Maximum : 8 sources externes")
            config = self.prepare(body, identifier)
            if identifier:
                require(
                    config["connector"] == self.sources[identifier]["connector"],
                    "Créez une nouvelle source pour changer de méthode",
                )
            identifier = identifier or secrets.token_hex(16)
            sources = copy.deepcopy(self.sources) | {identifier: config}
            self.source_store.update("sources", {"items": sources})
            self.sources = sources
            await self.stop_source(identifier)
            if self.running and config["enabled"]:
                self.jobs[identifier] = asyncio.create_task(self.run_source(identifier))
            self.notify()
            return self.public_source(identifier)

    async def stop_source(self, identifier):
        task = self.jobs.pop(identifier, None)
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self.connections[identifier] = False

    async def delete_source(self, identifier):
        async with self.source_lock:
            require(identifier in self.sources, "Source inconnue", 404)
            sources = copy.deepcopy(self.sources)
            del sources[identifier]
            self.source_store.update("sources", {"items": sources})
            self.sources = sources
            await self.stop_source(identifier)
            self.readings.pop(identifier, None)
            self.errors.pop(identifier, None)
            self.notify()
            return {"ok": True}

    def mqtt_status(self):
        return {
            "enabled": self.mqtt["enabled"],
            "port": self.mqtt["port"],
            "password_set": bool(self.mqtt["password"]),
            "username": USERNAME,
            "topic": TOPIC,
            "listening": self.mqtt_broker is not None,
            "error": self.mqtt_error,
        }

    async def replace_mqtt(self, config, dedicated):
        if self.mqtt_broker:
            await self.mqtt_broker.close()
            self.mqtt_broker = None
        self.mqtt_error = ""
        if self.running and dedicated and config["enabled"]:
            broker = SensorBroker(self, config)
            try:
                await broker.start()
            except Exception:
                self.mqtt_error = "Le broker MQTT n’a pas démarré. Vérifiez que le port est libre."
                raise APIError(409, self.mqtt_error) from None
            self.mqtt_broker = broker

    def prepare_mqtt(self, config):
        require(isinstance(config, dict) and not config.keys() - {"enabled", "port", "password"}, "Partage MQTT invalide")
        value = self.mqtt | config
        require(type(value["enabled"]) is bool, "Activation MQTT invalide")
        require(type(value["port"]) is int and 1024 <= value["port"] <= 65535, "Port MQTT invalide (1024 à 65535)")
        password = value["password"]
        require(isinstance(password, str) and len(password) <= 128 and "\x00" not in password, "Mot de passe MQTT invalide")
        value["password"] = password or self.mqtt["password"]
        require(not value["enabled"] or 12 <= len(value["password"]) <= 128,
                "Le partage MQTT nécessite un mot de passe de 12 à 128 caractères")
        return value

    async def set_dedicated(self, enabled, mqtt_config=None):
        require(type(enabled) is bool, "Activation invalide")
        async with self.source_lock:
            config = self.prepare_mqtt(mqtt_config) if mqtt_config is not None else self.mqtt
            changed = enabled != self.dedicated_enabled
            if changed or config != self.mqtt or self.mqtt_error:
                try:
                    await self.replace_mqtt(config, enabled)
                    self.source_store.update("dedicated", {"enabled": enabled, "mqtt": config})
                except (APIError, OSError):
                    if self.mqtt["enabled"] and self.dedicated_enabled:
                        try:
                            await self.replace_mqtt(self.mqtt, True)
                        except APIError:
                            pass
                    elif self.mqtt_broker:
                        await self.replace_mqtt(self.mqtt, False)
                    raise
            self.mqtt = config
            if changed:
                self.dedicated_enabled = enabled
                if self.usb_task:
                    self.usb_task.cancel()
                    await asyncio.gather(self.usb_task, return_exceptions=True)
                    self.usb_task = None
                self.connected = False
                if self.running and enabled:
                    self.usb_task = asyncio.create_task(super().run())
            self.notify()
            return self.source_status()

    def receive(self, identifier, record):
        if identifier not in self.sources:
            return
        readings = self.readings.setdefault(identifier, {})
        external = record["external_id"]
        if external not in readings and len(readings) >= MAX_DEVICES:
            victim = next((key for key in readings if key not in self.sources[identifier]["imports"]), None)
            if victim is None:
                return
            del readings[victim]
        previous = readings.get(external)
        record = copy.deepcopy(record)
        if previous and previous.get("last_seen"):
            if not record.get("last_seen") or instant(record["last_seen"]) < instant(previous["last_seen"]):
                record["temperature"], record["last_seen"] = previous["temperature"], previous["last_seen"]
        readings[external] = record
        self.notify()

    def connection(self, identifier, connected):
        self.connections[identifier] = connected
        if connected:
            self.errors[identifier] = ""
        self.notify()

    async def run_source(self, identifier):
        retry = 2
        try:
            while True:
                try:
                    config = copy.deepcopy(self.sources[identifier])
                    await provider(config).run(
                        lambda item: self.receive(identifier, item),
                        lambda value: self.connection(identifier, value),
                    )
                except asyncio.CancelledError:
                    raise
                except Exception as error:
                    self.errors[identifier] = (
                        error.message
                        if isinstance(error, APIError)
                        else "Connexion indisponible. Vérifiez l’adresse, les identifiants et le certificat."
                    )
                self.connection(identifier, False)
                await asyncio.sleep(retry)
                retry = min(30, retry * 2)
        finally:
            self.connection(identifier, False)

    async def probe(self, body, identifier=None):
        config = self.prepare(body, identifier)
        records = {}
        event = asyncio.Event()
        state = {"connected": False}

        def connection(value):
            state["connected"] = value
            if value:
                event.set()

        def receive(item):
            if len(records) < MAX_DEVICES or item["external_id"] in records:
                records[item["external_id"]] = item
            if identifier:
                self.receive(identifier, item)

        task = asyncio.create_task(provider(config).run(receive, connection))
        waiting = asyncio.create_task(event.wait())
        try:
            done, _ = await asyncio.wait({task, waiting}, timeout=10, return_when=asyncio.FIRST_COMPLETED)
            if task in done:
                await task
            require(state["connected"], "Connexion non établie après 10 secondes", 503)
            if config["connector"] in {"mqtt", "zigbee2mqtt"}:
                await asyncio.sleep(1.5)  # Collect retained discovery/state messages.
            if task.done():
                await task
            require(state["connected"], "La passerelle indique un réseau hors ligne", 503)
            return {"connected": True, "sensors": list(records.values())}
        except asyncio.CancelledError:
            raise
        except Exception as error:
            if isinstance(error, APIError):
                raise
            raise APIError(
                503, "Connexion impossible. Vérifiez l’adresse, les identifiants et le certificat"
            ) from None
        finally:
            for job in (task, waiting):
                job.cancel()
            await asyncio.gather(task, waiting, return_exceptions=True)

    def candidates_for(self, identifier):
        require(identifier in self.sources, "Source inconnue", 404)
        config = self.sources[identifier]
        existing = {s["id"] for s in self.list()}
        return [
            copy.deepcopy(record)
            | {
                "id": sensor_id(identifier, record),
                "imported": key in config["imports"],
                "duplicate": sensor_id(identifier, record) in existing and key not in config["imports"],
            }
            for key, record in self.readings.get(identifier, {}).items()
        ]

    def import_sensors(self, identifier, selection):
        require(identifier in self.sources, "Source inconnue", 404)
        require(
            isinstance(selection, list)
            and len(selection) <= MAX_DEVICES
            and all(isinstance(x, str) for x in selection),
            "Sélection invalide",
        )
        known = self.readings.get(identifier, {})
        previous = self.sources[identifier]["imports"]
        require(
            all(x in known or x in previous for x in selection),
            "Découvrez les capteurs avant de les importer",
        )
        candidates = {c["external_id"]: c for c in self.candidates_for(identifier)}
        require(
            all(not candidates.get(x, {}).get("duplicate") for x in selection),
            "Un capteur sélectionné est déjà disponible via une autre source",
            409,
        )
        sources = copy.deepcopy(self.sources)
        sources[identifier]["imports"] = list(dict.fromkeys(selection))
        catalog = sources[identifier].get("catalog", {})
        for external in selection:
            if external in known:
                catalog[external] = {
                    key: known[external][key]
                    for key in ("external_id", "name", "physical_id", "model", "manufacturer")
                }
        sources[identifier]["catalog"] = {key: value for key, value in catalog.items() if key in selection}
        sources[identifier]["aliases"] = {
            key: value for key, value in sources[identifier]["aliases"].items() if key in selection
        }
        self.source_store.update("sources", {"items": sources})
        self.sources = sources
        self.notify()
        return [sensor_id(identifier, known[x]) for x in selection if x in known]

    def list(self, at=None):
        local = super().list(at) if self.dedicated_enabled else []
        result = {
            s["id"]: s
            | {"source_id": "dedicated", "external_id": s["id"], "source_name": "Réseau Zigbee dédié"}
            for s in local
        }
        for source, config in self.sources.items():
            readings = self.readings.get(source, {})
            for external in config["imports"]:
                record = readings.get(external)
                if record is None:
                    # Keep stable associations visible while rediscovering after restart.
                    record = {
                        "external_id": external,
                        "name": external,
                        "temperature": None,
                        "humidity": None,
                        "battery": None,
                        "last_seen": "",
                        "model": "",
                        "manufacturer": "",
                    } | config.get("catalog", {}).get(external, {})
                identifier = sensor_id(source, record)
                if identifier in result:
                    continue
                state = reading_state(
                    record, config["enabled"] and self.connections.get(source, False), self.stale_after, at
                )
                result[identifier] = {
                    "id": identifier,
                    "name": config["aliases"].get(external, record["name"]),
                    "type": "temperature_sensor",
                    "driver": config["connector"],
                    "source_id": source,
                    "source_name": config["name"],
                    "external_id": external,
                    "temperature": record["temperature"],
                    "humidity": record["humidity"],
                    "battery": record["battery"],
                    "linkquality": None,
                    "last_seen": record["last_seen"],
                    "model": record["model"],
                    "manufacturer": record["manufacturer"],
                    "state": state,
                    "online": state == "online",
                    "switchable": False,
                }
        return sorted(result.values(), key=lambda item: item["id"])

    async def remove(self, identifier):
        external = next(
            (s for s in self.list() if s["id"] == identifier and s.get("source_id") != "dedicated"), None
        )
        if external is None:
            return await super().remove(identifier)
        source = external["source_id"]
        self.import_sensors(
            source, [x for x in self.sources[source]["imports"] if x != external["external_id"]]
        )
        return {"ok": True}

    async def rename(self, identifier, name):
        external = next(
            (s for s in self.list() if s["id"] == identifier and s.get("source_id") != "dedicated"), None
        )
        if external is None:
            return await super().rename(identifier, name)
        require(isinstance(name, str) and 0 < len(name.strip()) <= 80, "Nom invalide")
        sources = copy.deepcopy(self.sources)
        sources[external["source_id"]]["aliases"][external["external_id"]] = name.strip()
        self.source_store.update("sources", {"items": sources})
        self.sources = sources
        self.notify()
        return {"ok": True}

    async def run(self):
        self.running = True
        try:
            if self.dedicated_enabled:
                self.usb_task = asyncio.create_task(super().run())
            try:
                await self.replace_mqtt(self.mqtt, self.dedicated_enabled)
            except APIError:
                pass  # Sharing failure does not interrupt the coordinator.
            for identifier, config in self.sources.items():
                if config["enabled"]:
                    self.jobs[identifier] = asyncio.create_task(self.run_source(identifier))
            await asyncio.Event().wait()
        finally:
            self.running = False
            if self.mqtt_broker:
                await self.mqtt_broker.close()
                self.mqtt_broker = None
            jobs = list(self.jobs.values()) + ([self.usb_task] if self.usb_task else [])
            for task in jobs:
                task.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
            self.jobs.clear()
            self.usb_task = None
