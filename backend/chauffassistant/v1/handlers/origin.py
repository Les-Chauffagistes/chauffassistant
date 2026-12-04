"""LAN and browser-origin checks for local administration routes."""

import ipaddress
from urllib.parse import urlsplit


def same_origin(host, origin):
    try:
        hostname = urlsplit("http://" + host).hostname
        if not hostname:
            return False
        try:
            ip = ipaddress.ip_address(hostname)
            local = ip.is_private or ip.is_loopback or ip.is_link_local
            if ip.is_unspecified:
                local = False
        except ValueError:
            local = hostname == "localhost" or "." not in hostname or hostname.endswith(".local")
        parsed = urlsplit(origin) if origin else None
        return local and (parsed is None or (parsed.scheme in {"http", "https"} and parsed.netloc == host))
    except ValueError:
        return False
