"""Daily schedules, thermal regulation, calibration and safe miner allocation."""

import asyncio
import copy
import hashlib
import json
import math
import re
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from chauffassistant.models.errors import APIError, require
from chauffassistant.models.protocol import instant, now, stamp
from chauffassistant.models.validation import finite
from chauffassistant.repositories.storage import read_json, write_json


def defaults():
    return {
        "schedule": [],
        "timezone": "Europe/Paris",
        "preset_profiles": {},
        "preset_hold_seconds": 600,
        "recovery_minutes": 120,
        "anticipation_minutes": 15,
        "enabled": False,
        "mode": "observe",
        "target": 20,
        "band": 0.3,
        "max_temperature": 28,
        "interval_seconds": 180,
        "buildings": {},
        "rooms": {},
        "zones": [],
    }


def minute(value):
    require(
        isinstance(value, str) and re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", value),
        "Horaire invalide : utilisez HH:MM",
    )
    hour, mins = map(int, value.split(":"))
    return hour * 60 + mins


def contains(start, end, value):
    return start <= value < end if start < end else value >= start or value < end


def scheduled_target(config, zone, at):
    try:
        local = at.astimezone(ZoneInfo(config.get("timezone") or "Europe/Paris"))
    except (ZoneInfoNotFoundError, ValueError):
        return zone.get("target") if zone.get("target") is not None else config["target"]
    value = local.hour * 60 + local.minute
    for slot in zone.get("schedule") or []:
        if contains(minute(slot["start"]), minute(slot["end"]), value):
            return slot["target"]
    if zone.get("target") is not None:
        return zone["target"]
    for slot in config.get("schedule") or []:
        if contains(minute(slot["start"]), minute(slot["end"]), value):
            return slot["target"]
    return config["target"]


def validate(config, layout):
    require(
        isinstance(config.get("enabled"), bool) and isinstance(config.get("timezone"), str),
        "Types de régulation invalides",
    )
    require(
        isinstance(config.get("schedule"), list)
        and isinstance(config.get("zones"), list)
        and all(isinstance(config.get(k), dict) for k in ("preset_profiles", "buildings", "rooms")),
        "Structure de régulation invalide",
    )
    for zone in config["zones"]:
        require(
            isinstance(zone, dict)
            and isinstance(zone.get("enabled"), bool)
            and isinstance(zone.get("master_id", ""), str)
            and isinstance(zone.get("room_ids"), list)
            and all(isinstance(r, str) for r in zone["room_ids"]),
            "Types de zone invalides",
        )
    for building in config["buildings"].values():
        require(
            isinstance(building, dict)
            and not building.keys() - {"kind", "insulation", "location", "latitude", "longitude", "weather"}
            and isinstance(building.get("weather", False), bool),
            "Logement invalide",
        )
    for profile in config["rooms"].values():
        require(
            isinstance(profile, dict)
            and not profile.keys()
            - {"area", "height", "other_heating", "other_watts", "other_known", "inertia"}
            and isinstance(profile.get("other_known", False), bool)
            and isinstance(profile.get("other_heating", ""), str),
            "Profil de pièce invalide",
        )
    require(not config.keys() - defaults().keys(), "Champ de régulation inconnu")
    try:
        ZoneInfo(config["timezone"])
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        raise APIError(400, "Fuseau horaire invalide") from None
    for field, low, high in [
        ("target", 5, 26),
        ("band", 0.1, 2),
        ("max_temperature", 15, 35),
        ("interval_seconds", 60, 3600),
        ("preset_hold_seconds", 60, 3600),
        ("recovery_minutes", 30, 360),
        ("anticipation_minutes", 1, 30),
    ]:
        require(finite(config[field]) and low <= config[field] <= high, f"{field} : valeur hors limites")
    require(
        config["target"] < config["max_temperature"] and config["mode"] in {"observe", "control"},
        "Mode ou plafond invalide",
    )
    require(len(config["zones"]) <= 500 and len(config["rooms"]) <= 1000 and len(config["buildings"]) <= 100)
    for slots in [config["schedule"]] + [zone.get("schedule") or [] for zone in config["zones"]]:
        require(isinstance(slots, list) and len(slots) <= 48, "48 plages horaires maximum")
        occupied = set()
        for slot in slots:
            require(isinstance(slot, dict), "Plage horaire invalide")
            require(not slot.keys() - {"start", "end", "target"})
            start, end = minute(slot.get("start")), minute(slot.get("end"))
            target = slot.get("target")
            require(
                start != end and finite(target) and 5 <= target <= 26 and target < config["max_temperature"],
                "Plage horaire invalide",
            )
            minutes = {m for m in range(1440) if contains(start, end, m)}
            require(not occupied & minutes, "Les plages ne doivent pas se chevaucher")
            occupied |= minutes
    houses = {h["id"] for h in layout["houses"]}
    rooms = {r["id"]: r["house_id"] for r in layout["rooms"]}
    for key, building in config["buildings"].items():
        if key not in houses:
            continue
        require(
            building.get("kind") in {"house", "apartment"}
            and building.get("insulation") in {"good", "average", "poor"},
            "Type ou isolation invalide",
        )
        lat, lon = building.get("latitude"), building.get("longitude")
        require((lat is None) == (lon is None), "Coordonnées requises ensemble")
        if lat is not None:
            require(finite(lat) and finite(lon) and abs(lat) <= 90 and abs(lon) <= 180)
        require(not building.get("weather") or lat is not None, "Localisation requise pour la météo")
    for profile in config["rooms"].values():
        for key, low, high in [
            ("area", 0, 2000),
            ("height", 1.8, 10),
            ("inertia", 5, 100),
            ("other_watts", 0, 100000),
        ]:
            require(finite(profile.get(key)) and low <= profile[key] <= high, "Profil de pièce invalide")
    used, seen = set(), set()
    for zone in config["zones"]:
        require(
            isinstance(zone.get("id"), str)
            and 0 < len(zone["id"]) <= 100
            and zone["id"] not in seen
            and isinstance(zone.get("name"), str)
            and 0 < len(zone["name"]) <= 160
            and zone.get("house_id") in houses
            and zone.get("room_ids"),
            "Zone invalide",
        )
        require(
            not zone.keys()
            - {"id", "name", "house_id", "room_ids", "master_id", "enabled", "target", "schedule"}
        )
        seen.add(zone["id"])
        target = zone.get("target")
        require(
            target is None or (finite(target) and 5 <= target <= 26 and target < config["max_temperature"]),
            "Consigne locale invalide",
        )
        for room in zone["room_ids"]:
            require(
                rooms.get(room) == zone["house_id"] and room not in used,
                "Une pièce doit appartenir à une seule zone du même logement",
            )
            used.add(room)
            require(
                not zone.get("enabled") or config["rooms"].get(room, {}).get("area", 0) > 0, "Surface requise"
            )
        candidates = [
            a["id"]
            for a in layout["assignments"]
            if a["kind"] == "sensor" and a["room_id"] in zone["room_ids"]
        ]
        require(not zone.get("master_id") or zone["master_id"] in candidates, "Master hors zone")
        require(
            not zone.get("enabled")
            or (
                candidates
                and (len(candidates) == 1 or zone.get("master_id"))
                and zone["house_id"] in config["buildings"]
            ),
            "Master et logement requis pour la zone active",
        )
    require(len(config["preset_profiles"]) <= 1024)
    for key, levels in config["preset_profiles"].items():
        require(key and isinstance(levels, list) and len(levels) <= 32)
        ids, watts = set(), set()
        for level in levels:
            require(isinstance(level, dict) and not level.keys() - {"id", "watts"}, "Palier invalide")
            require(
                isinstance(level.get("id"), str)
                and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", level["id"])
                and not level["id"].startswith("chauff-")
                and level["id"] not in ids
                and finite(level.get("watts"))
                and 1 <= level["watts"] <= 100000
                and level["watts"] not in watts,
                "Preset calibré invalide",
            )
            ids.add(level["id"])
            watts.add(level["watts"])


class Regulator:
    def __init__(self):
        self.samples, self.time, self.demand = [], None, 0

    def update(self, at, seen, temperature, target, band, capacity, loss, other, outdoor, config):
        if self.samples and seen - self.samples[-1][0] > timedelta(minutes=20):
            self.samples = []
        if not self.samples or seen > self.samples[-1][0]:
            self.samples.append((seen, temperature))
        self.samples = [p for p in self.samples if seen - p[0] <= timedelta(minutes=30)]
        trend = 0
        if len(self.samples) >= 3 and seen - self.samples[0][0] >= timedelta(minutes=10):
            xs = [(p[0] - self.samples[0][0]).total_seconds() / 3600 for p in self.samples]
            ys = [p[1] for p in self.samples]
            count, sx, sy = len(xs), sum(xs), sum(ys)
            denominator = count * sum(x * x for x in xs) - sx * sx
            if denominator > 0:
                trend = max(-2, min(2, (count * sum(x * y for x, y in zip(xs, ys)) - sx * sy) / denominator))
        forecast = temperature + max(-0.5, min(0.5, trend * config["anticipation_minutes"] / 60))
        maintenance = max(0, loss * max(0, target - outdoor) - other) if outdoor is not None else 0
        raw = max(
            0,
            (loss * max(0, target - outdoor) if outdoor is not None else 0)
            + capacity * (target - forecast) / (config["recovery_minutes"] / 60)
            - other,
        )
        cut = temperature >= target + 2 * band
        if cut:
            raw = 0
        demand = raw
        if self.time and at > self.time and not cut:
            alpha = 1 - math.exp(-(at - self.time).total_seconds() / 300)
            demand = self.demand + alpha * (raw - self.demand)
        self.time, self.demand = at, demand
        return {
            "demand_watts": demand,
            "raw_demand_watts": raw,
            "maintenance_watts": maintenance,
            "trend_c_per_hour": trend,
            "forecast_temperature": forecast,
        }


def learn(model, point, capacity, prior):
    points = model.setdefault("points", [])
    if points and instant(point["time"]) <= instant(points[-1]["time"]):
        return
    if points and instant(point["time"]) - instant(points[-1]["time"]) > timedelta(minutes=10):
        points.clear()
    points.append(point)
    points[:] = [p for p in points if instant(point["time"]) - instant(p["time"]) <= timedelta(minutes=45)]
    if len(points) < 6:
        return
    first = points[0]
    hours = (instant(point["time"]) - instant(first["time"])).total_seconds() / 3600
    if hours < 0.5:
        return
    slope = (point["temperature"] - first["temperature"]) / hours
    delta = (point["temperature"] + first["temperature"] - point["outdoor"] - first["outdoor"]) / 2
    if delta < 5 or abs(slope) > 1:
        return
    energy = sum(
        (a["power"] + b["power"]) / 2 * (instant(b["time"]) - instant(a["time"])).total_seconds() / 3600
        for a, b in zip(points, points[1:])
    )
    estimate = (energy / hours - capacity * slope) / delta
    if finite(estimate) and prior * 0.25 <= estimate <= prior * 4:
        model["loss"] = 0.95 * (model.get("loss") or prior) + 0.05 * estimate
        model["windows"] = model.get("windows", 0) + 1


class Heating:
    def __init__(self, directory, installation, devices, sensors, weather, *, sensor_timeout=900):
        self.directory, self.installation, self.devices, self.sensors, self.weather = (
            Path(directory),
            installation,
            devices,
            sensors,
            weather,
        )
        self.sensor_timeout = sensor_timeout
        self.config = defaults() | read_json(self.directory / "heating.json", {})
        self.models = read_json(self.directory / "heating-models.json", {}) or {}
        self.states, self.last, self.owned, self.regulators = [], {}, {}, {}
        self.lock = asyncio.Lock()

    def owner(self, identifier):
        if self.config["enabled"] and self.config["mode"] == "control":
            room = next(
                (
                    a["room_id"]
                    for a in self.installation.layout["assignments"]
                    if a["kind"] == "miner" and a["id"] == identifier
                ),
                None,
            )
            return next((z for z in self.config["zones"] if z["enabled"] and room in z["room_ids"]), None)
        return None

    async def guard(self, identifier, action, mode):
        zone = self.owner(identifier)
        if zone:
            require(
                action == "mining" and mode == "stop",
                "Ce mineur est piloté par le thermostat ; désactivez sa zone pour reprendre la main",
                409,
            )
            zone["enabled"] = False
            try:
                write_json(self.directory / "heating.json", self.config)
            except OSError:
                await self.devices.command(identifier, "mining", {"mode": "stop"}, automated=True)
                raise

    async def save(self, config):
        config = defaults() | config
        validate(config, self.installation.layout)
        async with self.lock:
            write_json(self.directory / "heating.json", config)
            self.config = copy.deepcopy(config)
            for identifier in list(self.owned):
                if not self.owner(identifier):
                    await self.devices.command(identifier, "mining", {"mode": "stop"}, automated=True)
                    self.owned.pop(identifier, None)
                    self.last.pop(identifier, None)
        await self.tick()
        return self.config

    async def tick(self, at=None):
        async with self.lock:
            await self._tick(at or now())

    async def _tick(self, at):
        config, layout = self.config, self.installation.layout
        try:
            validate(config, layout)
            invalid = ""
        except (APIError, ValueError, TypeError, KeyError) as error:
            invalid = str(error)
        miners = {m["id"]: m for m in await self.devices.list()}
        sensors = {s["id"]: s for s in self.sensors.list(at)}
        states = []
        for zone in config["zones"]:
            target = scheduled_target(config, zone, at)
            rooms = set(zone["room_ids"])
            profiles = [config["rooms"].get(r, {}) for r in rooms]
            building = config["buildings"].get(zone["house_id"], {})
            area = sum(p.get("area", 0) for p in profiles)
            capacity = sum(p.get("area", 0) * p.get("height", 2.5) * p.get("inertia", 12) for p in profiles)
            other = sum(p.get("other_watts", 0) for p in profiles)
            loss = max(
                1,
                area
                * {"good": 0.8, "average": 1.8, "poor": 3.5}.get(building.get("insulation"), 1.8)
                * (0.7 if building.get("kind") == "apartment" else 1),
            )
            assignments = [a for a in layout["assignments"] if a["room_id"] in rooms]
            probes = [a["id"] for a in assignments if a["kind"] == "sensor"]
            identifier = zone.get("master_id") or (probes[0] if len(probes) == 1 else "")
            master = sensors.get(identifier, {})
            temperature = master.get("temperature")
            last_seen = master.get("last_seen")
            age = (at - instant(last_seen)).total_seconds() if last_seen else math.inf
            fresh = (
                master.get("state") == "online"
                and finite(temperature)
                and -10 <= temperature <= 50
                and -60 <= age < self.sensor_timeout
            )
            members = [
                miners.get(
                    a["id"],
                    {"id": a["id"], "name": a["id"], "online": False, "status": {}, "capabilities": {}},
                )
                for a in assignments
                if a["kind"] == "miner"
            ]
            state = {
                "id": zone["id"],
                "name": zone["name"],
                "house_id": zone["house_id"],
                "room_ids": zone["room_ids"],
                "master_id": identifier,
                "time": stamp(at),
                "target": target,
                "sensor_last_seen": last_seen or None,
                "sensor_timeout_seconds": self.sensor_timeout,
                "temperature": temperature if fresh else None,
                "state": "off",
                "reason": "Thermostat désactivé",
                "weather": {"source": "Sans météo", "temperature": None},
                "demand_watts": 0,
                "raw_demand_watts": 0,
                "maintenance_watts": 0,
                "trend_c_per_hour": 0,
                "forecast_temperature": None,
                "power_watts": sum(m["status"].get("power_watts", 0) for m in members if m["online"]),
                "power_available": all(m["online"] and m["status"].get("power_available") for m in members),
                "loss_wk": loss,
                "capacity_whk": capacity,
                "learning_windows": 0,
                "learning_reason": "Calibration en attente de météo extérieure",
                "decisions": [],
            }
            active = config["enabled"] and zone["enabled"]
            overheated = any(
                sensors.get(p, {}).get("state") == "online"
                and finite(sensors.get(p, {}).get("temperature"))
                and sensors[p]["temperature"] >= config["max_temperature"]
                for p in probes
            )
            holding_for_sensor = False
            if active:
                if invalid:
                    state.update(state="blocked", reason=invalid)
                elif not fresh:
                    state.update(state="safe", reason="Master absent ou mesure périmée : arrêt demandé")
                elif overheated:
                    state.update(state="safe", reason="Plafond de température atteint : arrêt demandé")
                elif age > 900:
                    if temperature >= target + 2 * config["band"]:
                        state.update(state="safe", reason="Dernière température au-dessus de la consigne")
                    else:
                        holding_for_sensor = True
                        state.update(
                            state="waiting_sensor",
                            reason="La sonde de référence ne transmet plus de température récente.",
                        )
                else:
                    state["weather"] = await self.weather.fetch(zone["house_id"], building, at)
                    signature = hashlib.sha256(
                        json.dumps(
                            [zone["room_ids"], identifier, building, profiles, assignments], sort_keys=True
                        ).encode()
                    ).hexdigest()
                    model = self.models.get(zone["id"])
                    if not model or model.get("signature") != signature:
                        model = {"signature": signature, "loss": loss, "windows": 0, "points": []}
                        self.models[zone["id"]] = model
                    eligible = (
                        state["power_available"]
                        and all(not m["status"].get("power_estimated") for m in members)
                        and all(p.get("other_heating") == "none" or p.get("other_known") for p in profiles)
                    )
                    outdoor = state["weather"].get("temperature")
                    if (
                        eligible
                        and outdoor is not None
                        and not state["weather"].get("error")
                        and (at - instant(master["last_seen"])).total_seconds() <= 300
                        and capacity > 0
                    ):
                        learn(
                            model,
                            {
                                "time": master["last_seen"],
                                "temperature": temperature,
                                "outdoor": outdoor,
                                "power": state["power_watts"] + other,
                            },
                            capacity,
                            loss,
                        )
                        state["learning_reason"] = (
                            "Coefficient affiné par les fenêtres historiques éligibles"
                            if model["windows"]
                            else "En attente de 30 minutes de relevés exploitables"
                        )
                    else:
                        model["points"] = []
                        if not eligible:
                            state["learning_reason"] = (
                                "Calibration suspendue : puissance estimée ou apport externe inconnu"
                            )
                    state["loss_wk"], state["learning_windows"] = model["loss"], model["windows"]
                    key = (signature, target, config["recovery_minutes"], config["anticipation_minutes"])
                    previous = self.regulators.get(zone["id"])
                    if previous is None or previous[0] != key:
                        previous = (key, Regulator())
                        self.regulators[zone["id"]] = previous
                    regulator = previous[1]
                    uncontrolled = sum(
                        m["status"].get("power_watts", 0) for m in members if not self.supported(m)
                    )
                    state.update(
                        regulator.update(
                            at,
                            instant(master["last_seen"]),
                            temperature,
                            target,
                            config["band"],
                            capacity,
                            model["loss"],
                            other + uncontrolled,
                            outdoor,
                            config,
                        )
                    )
                    state.update(
                        state="heating"
                        if temperature < target - config["band"] and state["demand_watts"] > 0
                        else "holding",
                        reason="Maintien selon les déperditions et la tendance de température",
                    )
                    if config["mode"] == "observe":
                        state.update(state="observe", reason="Simulation : aucune commande envoyée")
            remaining = state["demand_watts"]
            for miner in sorted(members, key=lambda m: m["id"]):
                decision = {"id": miner["id"], "name": miner["name"], "watts": 0, "status": "suggested"}
                caps = miner["capabilities"]
                if not miner["online"]:
                    decision["status"] = "offline"
                elif holding_for_sensor:
                    decision.update(
                        watts=miner["status"].get("power_watts", 0), status="waiting"
                    )
                    if config["mode"] == "control" and self.supported(miner):
                        self.owned[miner["id"]] = zone["id"]
                elif not self.supported(miner):
                    decision.update(status="manual", error="Puissance variable et arrêt pilotable requis")
                    if (
                        active
                        and config["mode"] == "control"
                        and caps.get("set_heat_mode")
                        and state["demand_watts"] == 0
                    ):
                        try:
                            await self.devices.command(
                                miner["id"], "heat-mode", {"mode": "low"}, automated=True
                            )
                            decision["status"] = "applied"
                        except Exception as error:
                            decision.update(status="error", error=str(error))
                else:
                    levels = self.levels(miner)
                    maximum = levels[-1]["watts"] if levels else caps["max_power_watts"]
                    minimum = 1 if levels else caps["min_power_watts"]
                    watts = max(minimum, min(maximum, math.floor(remaining + 0.5))) if remaining > 0 else 0
                    remaining -= watts
                    urgent = state["state"] in {"safe", "blocked"} or (
                        fresh and temperature >= target + 2 * config["band"]
                    )
                    if urgent:
                        watts = 0
                    decision = await self.apply(
                        miner, watts, at, urgent, active and config["mode"] == "control"
                    )
                    if active and config["mode"] == "control":
                        self.owned[miner["id"]] = zone["id"]
                state["decisions"].append(decision)
            if (
                active
                and state["state"] not in {"safe", "blocked"}
                and not any(self.supported(m) and m["online"] for m in members)
            ):
                state.update(
                    state="blocked", reason="Aucun mineur connecté avec puissance et arrêt pilotables"
                )
            if state["state"] in {"off", "safe", "blocked"}:
                self.regulators.pop(zone["id"], None)
                if zone["id"] in self.models:
                    self.models[zone["id"]]["points"] = []
            if holding_for_sensor:
                state.update(demand_watts=None, raw_demand_watts=None, maintenance_watts=None, trend_c_per_hour=None)
            if active:
                self.installation.append(
                    [
                        {
                            "id": zone["id"],
                            "kind": "zone",
                            "name": zone["name"],
                            "house_id": zone["house_id"],
                            "room_id": zone["room_ids"][0] if len(zone["room_ids"]) == 1 else "",
                            "data": state,
                        }
                    ]
                )
            states.append(state)
        for identifier in list(self.owned):
            if not self.owner(identifier):
                try:
                    await self.devices.command(identifier, "mining", {"mode": "stop"}, automated=True)
                    del self.owned[identifier]
                    self.last.pop(identifier, None)
                except Exception:
                    pass  # Keep ownership and retry the stop on the next cycle.
        active_zones = {zone["id"] for zone in config["zones"]}
        self.models = {key: value for key, value in self.models.items() if key in active_zones}
        self.regulators = {key: value for key, value in self.regulators.items() if key in active_zones}
        self.states = states
        write_json(self.directory / "heating-models.json", self.models)

    def levels(self, miner):
        if miner["status"].get("performance_mode") == "preset" or miner["capabilities"].get("set_heat_mode"):
            return sorted(self.config["preset_profiles"].get(miner["id"], []), key=lambda p: p["watts"])
        return []

    def supported(self, miner):
        caps = miner["capabilities"]
        return bool(
            (
                self.levels(miner)
                and ((caps.get("presets") and caps.get("start_stop")) or caps.get("set_heat_mode"))
            )
            or (
                caps.get("set_power_target")
                and caps.get("start_stop")
                and caps.get("min_power_watts", 0) > 0
                and caps.get("max_power_watts", 0) >= caps["min_power_watts"]
            )
        )

    async def apply(self, miner, watts, at, urgent, execute):
        identifier, status, caps = miner["id"], miner["status"], miner["capabilities"]
        decision = {"id": identifier, "name": miner["name"], "watts": watts, "status": "suggested"}
        last = self.last.get(identifier)
        levels = self.levels(miner)
        preset = None
        if levels:
            options = ([{"id": "", "watts": 0}] if caps.get("start_stop") else []) + levels
            current_id = status.get("heat_mode") if caps.get("set_heat_mode") else status.get("active_preset")
            current_id = current_id or (last["preset"] if last else None)
            current = next((i for i, p in enumerate(options) if p["id"] == current_id), -1)
            if caps.get("start_stop") and status.get("hashrate_available") and not status.get("hashrate_ths"):
                current = 0
            wanted = min(range(len(options)), key=lambda i: abs(options[i]["watts"] - watts))
            if urgent:
                wanted = 0
            elif current >= 0 and wanted != current:
                direction = 1 if wanted > current else -1
                current_watts = options[current]["watts"]
                adjacent_watts = options[current + direction]["watts"]
                gap = abs(adjacent_watts - current_watts)
                margin = min(gap * 0.25, max(5, gap * 0.15))
                threshold = (adjacent_watts + current_watts) / 2 + direction * margin
                if direction * (watts - threshold) < 0:
                    wanted = current
            if (
                not urgent
                and last
                and (at - instant(last["time"])).total_seconds()
                < max(self.config["interval_seconds"], self.config["preset_hold_seconds"])
            ):
                wanted = next(
                    (
                        i
                        for i, p in enumerate(options)
                        if p["id"] == last.get("preset") and p["watts"] == last["watts"]
                    ),
                    wanted,
                )
                decision.update(status="waiting", reason="Temps minimum entre changements de preset")
            preset, watts = options[wanted]["id"], options[wanted]["watts"]
            decision.update(preset=preset, watts=watts)
        elif (
            not urgent
            and last
            and (at - instant(last["time"])).total_seconds() < self.config["interval_seconds"]
        ):
            decision.update(status="waiting", reason="Intervalle minimum entre commandes")
        if not levels and status.get("performance_mode") == "preset" and watts > 0:
            decision.update(
                status="blocked",
                error="Renseignez les puissances mesurées des presets dans les réglages du thermostat",
            )
        if not execute or decision["status"] in {"waiting", "blocked"}:
            return decision
        try:
            if watts == 0 and caps.get("start_stop"):
                if (
                    last
                    and last["watts"] == 0
                    and status.get("hashrate_available")
                    and status.get("hashrate_ths", 0) == 0
                ):
                    decision["status"] = "unchanged"
                    return decision
                await self.devices.command(identifier, "mining", {"mode": "stop"}, automated=True)
                decision["status"] = "stopped"
            elif preset is not None:
                heat_mode = caps.get("set_heat_mode")
                active = status.get("heat_mode") if heat_mode else status.get("active_preset")
                running = status.get("hashrate_available") and status.get("hashrate_ths", 0) > 0
                same = preset == active or (last and last.get("preset") == preset and running)
                if same:
                    if heat_mode or running:
                        decision["status"] = "unchanged"
                        return decision
                    require(status.get("can_start"), status.get("start_blocked_reason") or "Démarrage bloqué")
                    await self.devices.command(identifier, "mining", {"mode": "start"}, automated=True)
                else:
                    action = "heat-mode" if heat_mode else "preset"
                    await self.devices.command(
                        identifier, action, {"mode": preset} if heat_mode else {"id": preset}, automated=True
                    )
                decision["status"] = "applied"
            else:
                running = status.get("hashrate_available") and status.get("hashrate_ths", 0) > 0
                require(
                    running or status.get("can_start"),
                    status.get("start_blocked_reason") or "Démarrage bloqué",
                )
                base = max(
                    caps["min_power_watts"],
                    (last["watts"] if last and last["watts"] > 0 else status.get("target_power", 0)),
                )
                watts = min(watts, base + max(50, math.floor(caps["max_power_watts"] * 0.1)))
                decision["watts"] = watts
                if running and abs(watts - status.get("target_power", 0)) < 50:
                    decision["status"] = "unchanged"
                    return decision
                await self.devices.command(identifier, "power-target", {"watts": watts}, automated=True)
                if not running:
                    refreshed = next((m for m in await self.devices.list() if m["id"] == identifier), {})
                    if not refreshed.get("online") or not refreshed.get("status", {}).get("can_start"):
                        decision.update(
                            status="waiting", reason="Puissance réglée, attente du firmware avant démarrage"
                        )
                        self.last[identifier] = {"watts": watts, "preset": preset, "time": stamp(at)}
                        return decision
                    await self.devices.command(identifier, "mining", {"mode": "start"}, automated=True)
                decision["status"] = "applied"
            self.last[identifier] = {"watts": watts, "preset": preset, "time": stamp(at)}
        except Exception as error:
            decision.update(status="error", error=str(error))
        return decision
