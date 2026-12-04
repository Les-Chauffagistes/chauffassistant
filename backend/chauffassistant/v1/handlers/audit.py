"""Command audit metadata. Never retain raw bodies, credentials or query strings."""

import ipaddress
import math
import re
import uuid


def context(request):
    peer = request.remote or ""
    client, provenance = peer, "socket"
    try:
        forwarded = request.headers.get("X-ChauffAssistant-Client-IP", "")
        if ipaddress.ip_address(peer).is_loopback and forwarded:
            client = str(ipaddress.ip_address(forwarded))
            provenance = "local_proxy_socket"
    except ValueError:
        pass
    return {
        "request_id": uuid.uuid4().hex,
        "peer_ip": peer,
        "client_ip": client,
        "client_ip_source": provenance,
        "actor": "unauthenticated_local",
    }


def parameters(route, body):
    """Allow only operational values; never copy arbitrary nested configuration."""
    action = route.rstrip("/").split("/")[-1]
    result = {}
    enums = {
        "switch": {"state": {"ON", "OFF"}},
        "mining": {"mode": {"start", "stop"}},
        "heat-mode": {"mode": {"low", "medium", "high"}},
        "performance": {"mode": {"tuner", "preset"}},
        "fan": {"mode": {"auto", "manual"}},
        "heating": {"mode": {"observe", "control"}},
    }
    for key, allowed in enums.get(action, {}).items():
        if isinstance(body.get(key), str) and body[key] in allowed:
            result[key] = body[key]
    for key in {
        "power-target": ["watts"],
        "permit-join": ["seconds"],
        "fan": ["speed"],
        "heating": ["target", "band", "enabled"],
        "apply": ["reboot"],
    }.get(action, []):
        value = body.get(key)
        if isinstance(value, (int, float, bool)) and (not isinstance(value, float) or math.isfinite(value)):
            result[key] = value
    if action == "preset" and isinstance(body.get("id"), str):
        if re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", body["id"]):
            result["preset_id"] = body["id"]
    return result
