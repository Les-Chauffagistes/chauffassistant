"""Sign the compatible Windows/Linux automatic-update envelope after native builds succeed."""

import argparse
import base64
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from chauffassistant.distribution.releases import installer_name, verify_manifest  # noqa: E402

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args()
    key = Ed25519PrivateKey.from_private_bytes(
        base64.b64decode(os.environ["RELEASE_SIGNING_KEY"], validate=True)
    )
    public = base64.b64encode(
        key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    ).decode()
    if public != os.environ["RELEASE_PUBLIC_KEY"]:
        raise SystemExit("Publication key does not match embedded trust key")
    assets = []
    # Keep the updater envelope compatible with already shipped two-asset clients.
    # macOS archives are listed in the complete manual download catalog instead.
    for platform in ("linux-x64", "windows-x64"):
        path = args.directory / installer_name(args.version, platform)
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        assets.append(
            {
                "platform": platform,
                "name": path.name,
                "size": path.stat().st_size,
                "sha256": digest.hexdigest(),
            }
        )
    data = {
        "version": args.version,
        "revision": args.revision,
        "channel": "preview" if "-" in args.version else "stable",
        "published_at": datetime.now(timezone.utc).isoformat(),
        "assets": assets,
    }
    raw = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    envelope = {
        "payload": base64.b64encode(raw).decode(),
        "signature": base64.b64encode(key.sign(raw)).decode(),
    }
    verify_manifest(envelope, public, channel=data["channel"])
    (args.directory / "server-manifest.json").write_text(json.dumps(envelope))
    (args.directory / "SHA256SUMS.txt").write_text(
        "\n".join(f"{a['sha256']}  {a['name']}" for a in assets) + "\n"
    )
