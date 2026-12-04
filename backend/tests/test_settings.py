import pytest
from chauffassistant.settings import Settings
from pydantic import ValidationError


@pytest.mark.parametrize(
    "name,value",
    [
        ("HTTP_ADDR", ":70000"),
        ("HTTP_ADDR", "8080"),
        ("SENSOR_STALE_AFTER", "0m"),
        ("SENSOR_STALE_AFTER", "tomorrow"),
        ("DISCOVERY_CIDR", "8.8.8.0/24"),
        ("DISCOVERY_CIDR", "192.168.0.0/16"),
        ("ZIGBEE_CHANNEL", "27"),
        ("ZIGBEE_BAUD_RATE", "12345"),
        ("LOG_LEVEL", "VERBOSE"),
    ],
)
def test_invalid_environment_is_rejected(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_are_validated_and_paths_are_derived(monkeypatch, tmp_path):
    monkeypatch.setenv("STATE_DIR", str(tmp_path / "preferences"))
    monkeypatch.setenv("HTTP_ADDR", "127.0.0.1:9090")
    monkeypatch.setenv("SENSOR_STALE_AFTER", "2h")
    monkeypatch.setenv("ZIGBEE_RTSCTS", "true")
    monkeypatch.setenv("OPEN_METEO_API_KEY", "test-secret-do-not-log")
    settings = Settings(_env_file=None)
    assert settings.host == "127.0.0.1" and settings.port == 9090
    assert settings.stale_seconds == 7200 and settings.zigbee_rtscts
    assert settings.zigbee_directory == tmp_path / "zigbee"
    assert "test-secret-do-not-log" not in repr(settings)
    with pytest.raises(ValidationError):
        settings.log_level = "DEBUG"
