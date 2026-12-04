"""Shared, explicitly bounded cloud relay protocol. Bodies use base64 on the wire."""

import base64
import hashlib
import re
from datetime import datetime, timezone
from urllib.parse import unquote, urlsplit

MAX_BODY = 1024 * 1024
MAX_RESPONSE = 2 * MAX_BODY
REQUEST_LIFETIME = 50
TOKEN = re.compile(r"^[a-zA-Z0-9_-]{20,160}$")


def now():
    return datetime.now(timezone.utc)


def stamp(value=None):
    return (value or now()).isoformat().replace("+00:00", "Z")


def instant(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def body_bytes(request):
    return base64.b64decode(request.get("body") or "", validate=True)


def fingerprint(request):
    return hashlib.sha256(
        request["method"].encode() + b"\n" + request["path"].encode() + b"\n" + body_bytes(request)
    ).hexdigest()


def allowed(method, path):
    if not isinstance(path, str) or len(path) > 4096 or any(c in path for c in "\\\r\n"):
        return False
    parsed = urlsplit(path)
    if parsed.scheme or parsed.netloc or parsed.fragment or not parsed.path.startswith("/api/v1/"):
        return False
    if any(code in parsed.path.lower() for code in ("%2f", "%5c", "%00")):
        return False
    parts = unquote(parsed.path)[8:].split("/")
    if any(p in ("", ".", "..") for p in parts):
        return False
    route = "/".join(parts)
    if method == "GET":
        return route in {
            "health",
            "devices",
            "devices/discovery",
            "sensors",
            "installation",
            "history",
            "heating",
            "heating/locations",
            "rooms",
            "pools",
            "zigbee/status",
            "zigbee/coordinator",
        } or (len(parts) == 3 and parts[0] == "devices" and parts[2] in {"presets", "preset-editor"})
    if parsed.query:
        return False
    if method == "PUT":
        return route in {"heating", "installation", "pools", "zigbee/coordinator"} or (
            len(parts) == 3
            and (
                (parts[0] == "sensors" and parts[2] in {"name", "switch"})
                or (
                    parts[0] == "devices"
                    and parts[2]
                    in {
                        "name",
                        "credentials",
                        "power-target",
                        "fan",
                        "mining",
                        "heat-mode",
                        "reboot",
                        "control-mode",
                        "preset",
                        "preset-editor",
                        "performance-mode",
                    }
                )
            )
        )
    if method == "POST":
        return route in {"devices/discover", "devices/discovery", "pools/apply", "zigbee/permit-join"} or (
            len(parts) == 3 and parts[0] == "devices" and parts[2] == "presets"
        )
    return False
