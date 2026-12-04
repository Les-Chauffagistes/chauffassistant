import base64
import hashlib

import pytest
from chauffassistant.models.protocol import allowed, fingerprint


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/api/v1/devices"),
        ("GET", "/api/v1/devices/discovery"),
        ("POST", "/api/v1/devices/discovery"),
        ("GET", "/api/v1/history?since=2026-01-01T00%3A00%3A00Z"),
        ("PUT", "/api/v1/devices/m1/power-target"),
        ("PUT", "/api/v1/sensors/plug/switch"),
        ("POST", "/api/v1/zigbee/permit-join"),
    ],
)
def test_allowed_routes(method, path):
    assert allowed(method, path)


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "http://localhost/api/v1/devices"),
        ("GET", "//localhost/api/v1/devices"),
        ("GET", "/api/v1/cloud"),
        ("GET", "/api/v1/sensors/events"),
        ("GET", "/api/v1/devices/../cloud"),
        ("GET", "/api/v1/devices/%2e%2e/cloud"),
        ("GET", "/api/v1/devices/a%2fb/presets"),
        ("GET", "/api/v1/devices/a%5cb/presets"),
        ("PUT", "/api/v1/heating?x=1"),
        ("DELETE", "/api/v1/devices"),
        ("GET", "/api/v1/devices#fragment"),
    ],
)
def test_rejected_routes(method, path):
    assert not allowed(method, path)


def test_wire_fingerprint_compatible_with_go():
    raw = b'{"watts":350}'
    request = {
        "method": "PUT",
        "path": "/api/v1/devices/m1/power-target",
        "body": base64.b64encode(raw).decode(),
    }
    assert fingerprint(request) == hashlib.sha256(b"PUT\n/api/v1/devices/m1/power-target\n" + raw).hexdigest()
