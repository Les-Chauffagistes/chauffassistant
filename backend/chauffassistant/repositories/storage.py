"""Durable local state, compatible with the original JSON and AES-GCM files."""

import copy
import json
import os
import secrets
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def read_json(path: Path, default):
    try:
        return json.loads(path.read_bytes())
    except FileNotFoundError:
        return copy.deepcopy(default)


def atomic_write(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        if os.name != "nt":
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def write_json(path: Path, value):
    atomic_write(path, json.dumps(value, ensure_ascii=False, allow_nan=False).encode())


class EncryptedSettings:
    def __init__(self, directory: Path):
        self.directory = directory
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        key_path = directory / "master.key"
        try:
            key = key_path.read_bytes()
        except FileNotFoundError:
            key = secrets.token_bytes(32)
            fd = os.open(key_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(key)
                stream.flush()
                os.fsync(stream.fileno())
        os.chmod(key_path, 0o600)
        self.cipher = AESGCM(key)
        self.path = directory / "devices.enc"
        try:
            raw = self.path.read_bytes()
            self.values = json.loads(self.cipher.decrypt(raw[:12], raw[12:], b"chauffassistant-devices-v1"))
        except FileNotFoundError:
            self.values = {}

    def get(self, key):
        return copy.deepcopy(self.values.get(key, {}))

    def update(self, key, value):
        values = copy.deepcopy(self.values)
        values[key] = value
        nonce = secrets.token_bytes(12)
        encrypted = self.cipher.encrypt(
            nonce, json.dumps(values, allow_nan=False).encode(), b"chauffassistant-devices-v1"
        )
        atomic_write(self.path, nonce + encrypted)
        self.values = values
