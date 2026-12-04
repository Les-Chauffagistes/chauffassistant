"""Verify signed release metadata and bounded native installer payloads."""

import base64
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

VERSION = re.compile(r"0|[1-9][0-9]*")
SEMVER = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-dev\.([1-9][0-9]*))?")
PLATFORMS = {"linux-x64": ".deb", "windows-x64": ".exe", "macos-arm64": ".pkg", "macos-x64": ".pkg"}
MAX_INSTALLER = 1024 * 1024 * 1024


def version_key(version):
    match = SEMVER.fullmatch(version)
    if not match:
        raise ValueError("Version de distribution invalide")
    major, minor, patch, preview = match.groups()
    return (int(major), int(minor), int(patch), preview is None, int(preview or 0))


def installer_name(version, platform):
    version_key(version)
    suffix = PLATFORMS[platform]
    return f"ChauffAssistant-{version}-{platform}{suffix}"


def verify_manifest(envelope, public_key, *, channel="stable"):
    if not isinstance(envelope, dict) or set(envelope) != {"payload", "signature"}:
        raise ValueError("Manifeste signé invalide")
    raw = base64.b64decode(envelope["payload"], validate=True)
    if len(raw) > 65536:
        raise ValueError("Manifeste trop volumineux")
    signature = base64.b64decode(envelope["signature"], validate=True)
    Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key, validate=True)).verify(signature, raw)
    data = json.loads(raw)
    version_key(data["version"])
    if data.get("channel") != channel or (channel == "stable" and "-" in data["version"]):
        raise ValueError("Canal de version refusé")
    published = datetime.fromisoformat(data["published_at"].replace("Z", "+00:00"))
    if published.tzinfo is None or (published - datetime.now(timezone.utc)).total_seconds() > 86400:
        raise ValueError("Date de publication invalide")
    if not re.fullmatch(r"[0-9a-f]{40}", data["revision"]):
        raise ValueError("Révision invalide")
    assets = data["assets"]
    # Existing signed Windows/Linux releases remain valid after adding macOS.
    if not isinstance(assets, list) or not 2 <= len(assets) <= len(PLATFORMS):
        raise ValueError("Installateurs manquants")
    found = set()
    for asset in assets:
        platform = asset["platform"]
        if platform in found or platform not in PLATFORMS:
            raise ValueError("Plateforme invalide")
        found.add(platform)
        if asset["name"] != installer_name(data["version"], platform):
            raise ValueError("Nom d’installateur invalide")
        if type(asset["size"]) is not int or not 0 < asset["size"] <= MAX_INSTALLER:
            raise ValueError("Taille d’installateur invalide")
        if not re.fullmatch(r"[0-9a-f]{64}", asset["sha256"]):
            raise ValueError("Empreinte invalide")
    if not {"linux-x64", "windows-x64"} <= found:
        raise ValueError("Installateurs manquants")
    return data


def verify_file(path: Path, asset):
    if path.is_symlink() or not path.is_file() or path.stat().st_size != asset["size"]:
        raise ValueError("Installateur incomplet ou invalide")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != asset["sha256"]:
        raise ValueError("Empreinte de l’installateur incorrecte")
