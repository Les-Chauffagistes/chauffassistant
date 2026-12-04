"""Validated source configuration and transport-independent sensor measurements."""

import copy
import hashlib
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

from chauffassistant.models.errors import require
from chauffassistant.models.protocol import instant, now, stamp
from chauffassistant.models.validation import finite

CONNECTORS = {"mqtt", "zigbee2mqtt", "home-assistant", "deconz", "http"}
MAX_DEVICES = 128
MAX_BYTES = 1024 * 1024
SECRET_FIELDS = {"password", "token"}


def field(value, path):
    """Dotted dictionary/list lookup only; no expressions or executable templates."""
    if not path:
        return value
    for key in path.split("."):
        if isinstance(value, dict):
            value = value.get(key)
        elif isinstance(value, list) and key.isdigit() and int(key) < len(value):
            value = value[int(key)]
        else:
            return None
    return value


def validate(config):
    require(isinstance(config, dict), "Source invalide")
    allowed = {
        "id",
        "name",
        "connector",
        "enabled",
        "url",
        "host",
        "port",
        "tls",
        "username",
        "password",
        "token",
        "base_topic",
        "interval",
        "rules",
        "imports",
        "aliases",
        "clear_credentials",
        "catalog",
    }
    require(not config.keys() - allowed, "Champ de source inconnu")
    c = copy.deepcopy(config)
    c.setdefault("enabled", True)
    c.setdefault("imports", [])
    c.setdefault("aliases", {})
    c.setdefault("catalog", {})
    require(c.get("connector") in CONNECTORS, "Méthode de connexion inconnue")
    require(isinstance(c.get("name"), str) and 0 < len(c["name"].strip()) <= 80, "Nom de source invalide")
    require(type(c["enabled"]) is bool, "Activation invalide")
    c["name"] = c["name"].strip()
    for key in ("username", "password", "token"):
        require(isinstance(c.get(key, ""), str) and len(c.get(key, "")) <= 4096, "Identifiant invalide")
        require(not any(x in c.get(key, "") for x in "\r\n"), "Identifiant invalide")
    c.setdefault("interval", 30)
    require(type(c["interval"]) is int and 5 <= c["interval"] <= 900, "Rafraîchissement : 5 à 900 secondes")
    if c["connector"] in {"mqtt", "zigbee2mqtt"}:
        require(
            isinstance(c.get("host"), str) and re.fullmatch(r"[A-Za-z0-9_.:\-]{1,253}", c["host"]),
            "Adresse du broker invalide (sans protocole ni chemin)",
        )
        c.setdefault("port", 8883 if c.get("tls") else 1883)
        c.setdefault("tls", False)
        require(
            type(c["port"]) is int and 1 <= c["port"] <= 65535 and type(c["tls"]) is bool,
            "Port ou TLS invalide",
        )
        c.setdefault("base_topic", "zigbee2mqtt")
        require(
            isinstance(c["base_topic"], str)
            and 0 < len(c["base_topic"]) <= 200
            and not any(x in c["base_topic"] for x in "+#\x00\r\n")
            and not c["base_topic"].endswith("/"),
            "Préfixe MQTT invalide",
        )
    else:
        require(isinstance(c.get("url"), str) and len(c["url"]) <= 2048, "URL invalide")
        u = urlsplit(c["url"])
        require(
            u.scheme in {"http", "https"}
            and u.hostname
            and not u.username
            and not u.password
            and not u.query
            and not u.fragment,
            "URL HTTP(S) sans identifiant, requête ou fragment requise",
        )
        try:
            require(u.port is None or 1 <= u.port <= 65535, "Port invalide")
        except ValueError:
            require(False, "Port invalide")
        c["url"] = c["url"].rstrip("/")
        if c["connector"] in {"home-assistant", "deconz"}:
            require(u.path in {"", "/"}, "Indiquez l’origine de la passerelle, sans /api")
            require(bool(c.get("token")), "Token ou clé API nécessaire")
    require(
        isinstance(c["imports"], list)
        and len(c["imports"]) <= MAX_DEVICES
        and all(isinstance(x, str) and len(x) <= 300 for x in c["imports"]),
        "Sélection invalide",
    )
    require(
        isinstance(c["aliases"], dict)
        and len(c["aliases"]) <= MAX_DEVICES
        and all(
            isinstance(k, str) and isinstance(v, str) and 0 < len(v) <= 80 for k, v in c["aliases"].items()
        ),
        "Noms locaux invalides",
    )
    if c["connector"] in {"mqtt", "http"}:
        require(isinstance(c.get("rules"), list) and 0 < len(c["rules"]) <= 32, "Ajoutez au moins un capteur")
        seen = set()
        for rule in c["rules"]:
            require(
                isinstance(rule, dict)
                and not rule.keys()
                - {
                    "id",
                    "name",
                    "topic",
                    "temperature",
                    "humidity",
                    "battery",
                    "timestamp",
                    "available",
                    "unit",
                    "physical_id",
                    "identity",
                },
                "Capteur invalide",
            )
            require(
                isinstance(rule.get("id"), str)
                and re.fullmatch(r"[a-zA-Z0-9_-]{1,50}", rule["id"])
                and rule["id"] not in seen,
                "Identifiant de capteur invalide ou dupliqué",
            )
            seen.add(rule["id"])
            require(
                isinstance(rule.get("name"), str) and 0 < len(rule["name"]) <= 80, "Nom de capteur invalide"
            )
            for key in ("temperature", "humidity", "battery", "timestamp", "available", "identity"):
                require(
                    key not in rule
                    or (
                        isinstance(rule[key], str)
                        and len(rule[key]) <= 200
                        and re.fullmatch(r"[A-Za-z0-9_.-]*", rule[key])
                    ),
                    "Chemin JSON invalide",
                )
            require("temperature" in rule, "Indiquez le chemin de température (vide pour une valeur simple)")
            require(rule.get("unit", "C") in {"C", "F", "K"}, "Unité inconnue")
            require(not rule.get("physical_id") or physical_id(rule["physical_id"]), "Adresse IEEE invalide")
            if c["connector"] == "mqtt":
                topic = rule.get("topic")
                require(
                    isinstance(topic, str)
                    and 0 < len(topic) <= 240
                    and not any(x in topic for x in "\x00\r\n"),
                    "Topic MQTT invalide",
                )
                levels = topic.split("/")
                require(
                    all(
                        ("#" not in level or (level == "#" and i == len(levels) - 1))
                        and ("+" not in level or level == "+")
                        for i, level in enumerate(levels)
                    ),
                    "Filtre MQTT invalide",
                )
    return c


def physical_id(value):
    if not isinstance(value, str):
        return ""
    value = value.split("-", 1)[0].lower().replace(":", "").removeprefix("0x")
    return "0x" + value if re.fullmatch(r"[0-9a-f]{16}", value) else ""


def sensor_id(source, sample):
    physical = physical_id(sample.get("physical_id"))
    return (
        "zigbee-" + physical
        if physical
        else "external-" + source + "-" + hashlib.sha256(sample["external_id"].encode()).hexdigest()[:20]
    )


def observation(value, *, fallback=False):
    try:
        if isinstance(value, str) and value:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt
        elif finite(value) and value > 0:
            dt = datetime.fromtimestamp(value / 1000 if value > 1e12 else value, timezone.utc)
        else:
            dt = now() if fallback and value in (None, "") else None
        return stamp(dt) if dt and (dt - now()).total_seconds() <= 60 else ""
    except (ValueError, OverflowError, OSError):
        return ""


def number(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        result = float(value)
        return result if finite(result) else None
    except (ValueError, TypeError):
        return None


def sample(
    identifier,
    name,
    temperature=None,
    *,
    unit="C",
    humidity=None,
    battery=None,
    timestamp=None,
    fallback=False,
    available=True,
    physical="",
    model="",
    manufacturer="",
):
    raw_temperature = temperature
    temperature = number(temperature)
    if temperature is not None:
        temperature = (
            (temperature - 32) * 5 / 9
            if unit in {"F", "°F"}
            else temperature - 273.15
            if unit == "K"
            else temperature
        )
        temperature = temperature if -80 <= temperature <= 100 else None
    humidity, battery = number(humidity), number(battery)
    observed = observation(timestamp, fallback=fallback) if temperature is not None else ""
    valid_time = timestamp in (None, "") or bool(observed)
    return {
        "external_id": str(identifier)[:300],
        "name": str(name)[:80],
        "temperature": temperature,
        "humidity": humidity if humidity is not None and 0 <= humidity <= 100 else None,
        "battery": battery if battery is not None and 0 <= battery <= 100 else None,
        "last_seen": observed,
        "available": available is True
        and valid_time
        and (raw_temperature is None or temperature is not None),
        "physical_id": physical_id(physical),
        "model": str(model)[:80],
        "manufacturer": str(manufacturer)[:80],
    }


def mapped(rule, payload, identifier=None, *, retained=False):
    value = field(payload, rule["available"]) if rule.get("available") else True
    available = (
        value is True
        or value == 1
        or (
            isinstance(value, str)
            and value.lower() in {"online", "available", "on", "true", "connected", "ok"}
        )
    )
    available = available and field(payload, rule["temperature"]) is not None
    if rule.get("timestamp") and field(payload, rule["timestamp"]) in (None, ""):
        available = False
    return sample(
        identifier or rule["id"],
        rule["name"],
        field(payload, rule["temperature"]),
        unit=rule.get("unit", "C"),
        humidity=field(payload, rule["humidity"]) if rule.get("humidity") else None,
        battery=field(payload, rule["battery"]) if rule.get("battery") else None,
        timestamp=field(payload, rule["timestamp"]) if rule.get("timestamp") else None,
        fallback=not retained and not rule.get("timestamp"),
        available=available,
        physical=rule.get("physical_id")
        or (field(payload, rule["identity"]) if rule.get("identity") else ""),
    )


def reading_state(record, connected, stale_after, at=None):
    if not connected or not record.get("available", True):
        return "offline"
    if not record.get("last_seen"):
        return "waiting"
    return (
        "online"
        if -60 <= ((at or now()) - instant(record["last_seen"])).total_seconds() <= stale_after
        else "stale"
    )
