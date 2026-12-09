"""Automatic versions for the standalone server installers."""

import argparse
import json
import re
import subprocess
from pathlib import Path


def choose(base, tags, *, preview=False, run=1):
    if preview:
        return base + f"-dev.{int(run)}"
    current = tuple(map(int, base.split(".")))
    published = (
        tuple(map(int, tag.removeprefix("server-v").split(".")))
        for tag in tags
        if re.fullmatch(r"server-v[0-9]+\.[0-9]+\.[0-9]+", tag)
    )
    latest = max(published, default=None)
    if latest is None or latest < current:
        return base
    major, minor, patch = latest
    return f"{major}.{minor}.{patch + 1}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--run", type=int, default=1)
    args = parser.parse_args()
    base = json.loads(Path(".release-please-manifest.json").read_text())["."]
    tags = subprocess.check_output(["git", "tag", "--list", "server-v*"], text=True).splitlines()
    # Published installer versions from before the public repository migration.
    if not args.preview:
        tags.append("server-v0.2.8")
    print(choose(base, tags, preview=args.preview, run=args.run))
