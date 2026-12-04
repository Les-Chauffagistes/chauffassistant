"""Start the frozen backend and bundled Next server on loopback, with empty test state."""

import argparse
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


def port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def smoke(bundle):
    metadata = json.loads((bundle / "distribution.json").read_text())
    backend_port, frontend_port = port(), port()
    while frontend_port == backend_port:
        frontend_port = port()
    windows = sys.platform == "win32"
    executable = bundle / ("chauffassistant.exe" if windows else "chauffassistant")
    node = bundle / "node" / ("node.exe" if windows else "bin/node")
    processes = []
    log = bundle.parent / "smoke.log"
    with (
        tempfile.TemporaryDirectory(prefix="chauffassistant-smoke-") as directory,
        log.open("wb") as output,
    ):
        state = Path(directory)
        env = {
            **os.environ,
            "HTTP_ADDR": f"127.0.0.1:{backend_port}",
            "PORT": str(frontend_port),
            "HOSTNAME": "127.0.0.1",
            "BACKEND_URL": f"http://127.0.0.1:{backend_port}",
            "STATE_DIR": str(state / "state"),
            "ZIGBEE_DATA_DIR": str(state / "zigbee"),
            "SSH_KNOWN_HOSTS": str(state / "known_hosts"),
            "DISCOVERY_CIDR": "127.0.0.0/30",
            "VERSION": metadata["version"],
            "REVISION": metadata["revision"],
            "NODE_ENV": "production",
            "UPDATE_MANAGED": "false",
        }
        try:
            subprocess.run(
                [
                    str(node),
                    "-e",
                    "require('@serialport/bindings-cpp'); require('zigbee-herdsman');"
                    " require('zigbee-herdsman-converters')",
                ],
                cwd=bundle / "zigbee",
                stdout=output,
                stderr=output,
                check=True,
                timeout=30,
            )
            processes.append(
                subprocess.Popen(
                    [str(executable), "--backend"],
                    cwd=bundle,
                    env=env,
                    stdout=output,
                    stderr=output,
                )
            )
            processes.append(
                subprocess.Popen(
                    [str(node), "--require", "./audit-peer.cjs", "server.js"],
                    cwd=bundle / "frontend",
                    env=env,
                    stdout=output,
                    stderr=output,
                )
            )
            for _ in range(60):
                if any(process.poll() is not None for process in processes):
                    raise RuntimeError("A bundled server exited during startup")
                try:
                    with urllib.request.urlopen(
                        f"http://127.0.0.1:{frontend_port}/api/v1/health", timeout=1
                    ) as response:
                        health = json.load(response)
                    with urllib.request.urlopen(
                        f"http://127.0.0.1:{frontend_port}/", timeout=1
                    ) as response:
                        html = response.read().decode()
                    assert (
                        health["status"] == "ok"
                        and health["revision"] == metadata["revision"]
                    )
                    assert "Version " + metadata["version"] in re.sub(
                        "<[^>]*>", "", html
                    )
                    print("Frozen backend, frontend proxy and runtime version: OK")
                    return
                except (OSError, ValueError):
                    time.sleep(0.5)
            raise RuntimeError("Bundled server did not become healthy")
        finally:
            for process in reversed(processes):
                if process.poll() is None:
                    process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", type=Path, required=True)
    args = parser.parse_args()
    try:
        smoke(args.bundle.resolve())
    except Exception:
        log = args.bundle.resolve().parent / "smoke.log"
        if log.exists():
            print(log.read_text(errors="replace")[-6000:])
        raise
