from datetime import timedelta

from chauffassistant.models.protocol import now, stamp
from chauffassistant.services.sensors import Sensors


def inventory(model="S60ZBTPF"):
    return {
        "type": "inventory",
        "devices": [
            {
                "ieee_address": "0x123",
                "friendly_name": "Prise",
                "type": "Router",
                "definition": {
                    "vendor": "SONOFF",
                    "model": model,
                    "exposes": [
                        {"type": "switch", "features": [{"property": "state"}]},
                        {"property": "power"},
                        {"property": "energy"},
                    ],
                },
            }
        ],
    }


def test_plug_zero_watts_and_confirmed_state_are_retained(tmp_path):
    service = Sensors(tmp_path)
    service.frame(inventory())
    service.frame({"type": "status", "state": "online"})
    service.frame({"type": "state", "name": "Prise", "payload": {"power": 0, "energy": 1.2, "state": "OFF"}})
    plug = service.list()[0]
    assert (
        plug["power"] == 0
        and plug["energy"] == 1.2
        and plug["relay_state"] == "OFF"
        and plug["switchable"]
        and plug["state"] == "online"
    )
    assert service.list(now() + timedelta(minutes=16))[0]["state"] == "stale"


def test_retained_readings_without_timestamp_are_not_fresh(tmp_path):
    service = Sensors(tmp_path)
    service.frame(inventory())
    service.frame({"type": "status", "state": "online"})
    service.frame({"type": "state", "name": "Prise", "retained": True, "payload": {"power": 10}})
    assert service.list()[0]["state"] == "waiting"
    service.frame(
        {
            "type": "state",
            "name": "Prise",
            "retained": True,
            "payload": {"power": 10, "last_seen": stamp(now() - timedelta(hours=1))},
        }
    )
    assert service.list()[0]["state"] == "stale"


def test_unknown_plug_model_does_not_get_write_capability(tmp_path):
    service = Sensors(tmp_path)
    service.frame(inventory("OtherModel"))
    assert not service.list()[0]["switchable"]
