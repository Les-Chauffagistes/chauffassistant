import json
import os

import pytest
from chauffassistant.models.errors import APIError
from chauffassistant.models.protocol import now
from chauffassistant.repositories.installation import Installation
from chauffassistant.repositories.storage import EncryptedSettings, read_json, write_json
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def test_original_go_encrypted_format_is_read_and_preserved(tmp_path):
    key = bytes(range(32))
    nonce = bytes(range(12))
    values = {"miner": {"username": "root", "password": "secret"}}
    (tmp_path / "master.key").write_bytes(key)
    raw = nonce + AESGCM(key).encrypt(nonce, json.dumps(values).encode(), b"chauffassistant-devices-v1")
    (tmp_path / "devices.enc").write_bytes(raw)
    settings = EncryptedSettings(tmp_path)
    assert settings.get("miner") == values["miner"]
    settings.update("miner", settings.get("miner") | {"name": "Salon"})
    assert b"secret" not in (tmp_path / "devices.enc").read_bytes()
    assert EncryptedSettings(tmp_path).get("miner")["password"] == "secret"
    assert os.stat(tmp_path / "devices.enc").st_mode & 0o777 == 0o600


def test_corrupt_state_is_never_silently_reset(tmp_path):
    path = tmp_path / "cloud.json"
    path.write_text("{bad")
    with pytest.raises(ValueError):
        read_json(path, {})


def test_installation_validation_and_history(tmp_path):
    store = Installation(tmp_path)
    layout = {
        "houses": [{"id": "home", "name": "Maison"}],
        "rooms": [{"id": "living", "name": "Salon", "house_id": "home"}],
        "assignments": [{"id": "sensor", "kind": "sensor", "room_id": "living"}],
    }
    store.save(layout)
    store.append([{"id": "sensor", "name": "Sonde", "kind": "sensor", "data": {"temperature": 20}}])
    result = store.history(now().replace(hour=0, minute=0, second=0, microsecond=0), {})
    assert result[0]["house_id"] == "home" and result[0]["room_id"] == "living"
    assert Installation(tmp_path).layout == layout
    with pytest.raises(APIError):
        store.save(layout | {"rooms": layout["rooms"] * 2})
    assert Installation(tmp_path).layout == layout


def test_atomic_write_retains_permissions(tmp_path):
    path = tmp_path / "sub" / "test.json"
    write_json(path, {"ok": True})
    assert read_json(path, {}) == {"ok": True}
    assert os.stat(path).st_mode & 0o777 == 0o600
