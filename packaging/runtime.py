"""Manage the bundled Python/Node processes; installer owns service registration."""

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import urllib.request
import webbrowser
from pathlib import Path

from chauffassistant.distribution.releases import (
    verify_file,
    verify_manifest,
    version_key,
)
from chauffassistant.repositories.storage import write_json


def bundle_root():
    return (
        Path(sys.executable).resolve().parent
        if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parents[3]
    )


def data_root():
    if sys.platform == "win32":
        return Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "ChauffAssistant"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/ChauffAssistant"
    return Path("/var/lib/chauffassistant")


def executable_args(*args):
    return (
        [sys.executable, *args]
        if getattr(sys, "frozen", False)
        else [sys.executable, __file__, *args]
    )


def load_release(root):
    return json.loads((root / "distribution.json").read_text())


def windows_job(children):
    if sys.platform != "win32":
        return None
    import win32api
    import win32con
    import win32job

    # pywin32 requires a string for the name; an empty name creates a private job.
    job = win32job.CreateJobObject(None, "")
    info = win32job.QueryInformationJobObject(
        job, win32job.JobObjectExtendedLimitInformation
    )
    info["BasicLimitInformation"]["LimitFlags"] |= (
        win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    )
    win32job.SetInformationJobObject(
        job, win32job.JobObjectExtendedLimitInformation, info
    )
    for child in children:
        handle = win32api.OpenProcess(
            win32con.PROCESS_SET_QUOTA | win32con.PROCESS_TERMINATE, False, child.pid
        )
        try:
            win32job.AssignProcessToJobObject(job, handle)
        finally:
            win32api.CloseHandle(handle)
    return job


def stop_children(children):
    for child in reversed(children):
        if child.poll() is None:
            child.terminate()
    for child in reversed(children):
        try:
            child.wait(timeout=12)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


def secure_directory(path):
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if sys.platform == "win32":
        import win32security

        descriptor = win32security.ConvertStringSecurityDescriptorToSecurityDescriptor(
            "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)", win32security.SDDL_REVISION_1
        )
        win32security.SetFileSecurity(
            str(path),
            win32security.DACL_SECURITY_INFORMATION
            | win32security.PROTECTED_DACL_SECURITY_INFORMATION,
            descriptor,
        )
    else:
        path.chmod(0o700)
    return path


def prepare_install(root, state, *, cache_root=None):
    """Reverify everything in the privileged supervisor, then use a private copy."""
    config = load_release(root)
    updates = state / "updates"
    request = json.loads((updates / "install-request.json").read_text())
    manifest = verify_manifest(
        json.loads((updates / "manifest.json").read_text()),
        config["public_key"],
        channel=config["channel"],
    )
    if request != {"version": manifest["version"], "platform": config["platform"]}:
        raise ValueError("Demande d’installation invalide")
    if version_key(manifest["version"]) <= version_key(config["version"]):
        raise ValueError("Retour à une ancienne version refusé")
    asset = next(a for a in manifest["assets"] if a["platform"] == config["platform"])
    source = updates / asset["name"]
    # No privileged execution from a directory writable by the backend.
    cache = (
        root.parent / ".chauffassistant-installer"
        if sys.platform == "win32"
        else Path("/var/cache/chauffassistant-installer")
    )
    cache = cache_root or cache
    secure_directory(cache)
    private = Path(tempfile.mkdtemp(prefix="release-", dir=cache))
    target = private / asset["name"]
    verify_file(source, asset)
    shutil.copyfile(source, target)
    target.chmod(0o600)
    verify_file(target, asset)
    return target, manifest["version"], private


def write_result(updates, result):
    path = updates / "result.json"
    write_json(path, result)
    if sys.platform == "linux" and os.geteuid() == 0:
        import pwd

        account = pwd.getpwnam("chauffassistant")
        os.chown(path, account.pw_uid, account.pw_gid)


def perform_install(root, state):
    updates = state / "updates"
    try:
        target, version, private = prepare_install(root, state)
        (updates / "install-request.json").unlink(missing_ok=True)
        # Copy persistent state before running an installer; never put secrets in logs.
        backup = private / "backup"
        backup.mkdir(mode=0o700)
        for name in ("state", "zigbee"):
            if (state / name).exists():
                shutil.copytree(state / name, backup / name, symlinks=True)
        if sys.platform == "win32":
            code = subprocess.run(
                [str(target), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                check=False,
            ).returncode
        else:
            code = subprocess.run(
                ["/usr/bin/dpkg", "--install", str(target)], check=False
            ).returncode
        result = {"version": version, "success": code == 0, "installer_exit_code": code}
    except Exception:
        (updates / "install-request.json").unlink(missing_ok=True)
        result = {
            "success": False,
            "error": "Installation refusée ou interrompue ; consultez le journal du service.",
        }
    # Installer success is distinct from application health after restart.
    updates.mkdir(parents=True, exist_ok=True)
    write_result(updates, result)


def supervise(stop=None, *, root=None, state=None):
    stop = stop or threading.Event()
    root, state = root or bundle_root(), state or data_root()
    config = load_release(root)
    state.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        secure_directory(state)
    for name in ("state", "zigbee", "updates"):
        (state / name).mkdir(exist_ok=True, mode=0o700)
    child_options = {}
    if sys.platform == "linux" and os.geteuid() == 0:
        import grp
        import pwd

        account = pwd.getpwnam("chauffassistant")
        for directory in [state, *(state / n for n in ("state", "zigbee", "updates"))]:
            os.chown(directory, account.pw_uid, account.pw_gid)
        groups = [g.gr_gid for g in grp.getgrall() if "chauffassistant" in g.gr_mem]
        child_options = {
            "user": account.pw_uid,
            "group": account.pw_gid,
            "extra_groups": groups,
        }
    node = root / "node" / ("node.exe" if sys.platform == "win32" else "bin/node")
    env = {
        **os.environ,
        "HTTP_ADDR": "127.0.0.1:8080",
        "HOSTNAME": "0.0.0.0",
        "PORT": "5173",
        "BACKEND_URL": "http://127.0.0.1:8080",
        "NODE_ENV": "production",
        "NEXT_TELEMETRY_DISABLED": "1",
        "VERSION": config["version"],
        "REVISION": config["revision"],
        "STATE_DIR": str(state / "state"),
        "ZIGBEE_DATA_DIR": str(state / "zigbee"),
        "ZIGBEE_NODE": str(node),
        "ZIGBEE_SCRIPT": str(root / "zigbee/bridge.mjs"),
        "SSH_KNOWN_HOSTS": str(state / "known_hosts"),
        "UPDATE_BASE_URL": "" if sys.platform == "darwin" else config["base_url"],
        "UPDATE_PUBLIC_KEY": "" if sys.platform == "darwin" else config["public_key"],
        "UPDATE_PLATFORM": config["platform"],
        "UPDATE_CHANNEL": config["channel"],
        "UPDATE_MANAGED": "false" if sys.platform == "darwin" else "true",
    }
    children = []
    job = None
    try:
        children.append(
            subprocess.Popen(
                executable_args("--backend"), cwd=root, env=env, **child_options
            )
        )
        children.append(
            subprocess.Popen(
                [str(node), "--require", "./audit-peer.cjs", "server.js"],
                cwd=root / "frontend",
                env=env,
                **child_options,
            )
        )
        job = windows_job(children)
        while not stop.wait(2):
            if any(child.poll() is not None for child in children):
                raise RuntimeError("Un processus serveur s’est arrêté")
            if (
                sys.platform != "darwin"
                and (state / "updates/install-request.json").exists()
            ):
                try:
                    # Check once before scheduling; the independent process checks again.
                    target, _, private = prepare_install(root, state)
                    if sys.platform == "win32":
                        # Installer must be able to replace the original executable.
                        helper = private / "helper"
                        shutil.copytree(root, helper)
                        subprocess.Popen(
                            [str(helper / "chauffassistant.exe"), "--perform-update"],
                            cwd=helper,
                            creationflags=subprocess.DETACHED_PROCESS
                            | subprocess.CREATE_NEW_PROCESS_GROUP,
                        )
                    else:
                        shutil.rmtree(private)
                        subprocess.run(
                            [
                                "systemd-run",
                                "--unit=chauffassistant-update",
                                "--collect",
                                "--no-block",
                                *executable_args("--perform-update"),
                            ],
                            check=True,
                        )
                    # Let the native installer own the stop/start sequence.
                    while (
                        state / "updates/install-request.json"
                    ).exists() and not stop.wait(1):
                        pass
                    stop.wait(10)
                except Exception:
                    (state / "updates/install-request.json").unlink(missing_ok=True)
                    write_result(
                        state / "updates",
                        {
                            "success": False,
                            "error": "Mise à jour refusée par le superviseur",
                        },
                    )
    finally:
        stop_children(children)
        if job is not None:
            job.Close()


def windows_service():
    import servicemanager
    import win32service
    import win32serviceutil

    class Service(win32serviceutil.ServiceFramework):
        _svc_name_ = "ChauffAssistant"
        _svc_display_name_ = "ChauffAssistant Server"

        def __init__(self, args):
            super().__init__(args)
            self.stop = threading.Event()

        def SvcStop(self):
            self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
            self.stop.set()

        def SvcDoRun(self):
            supervise(self.stop)

    servicemanager.Initialize()
    servicemanager.PrepareToHostSingle(Service)
    servicemanager.StartServiceCtrlDispatcher()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", action="store_true")
    parser.add_argument("--windows-service", action="store_true")
    parser.add_argument("--perform-update", action="store_true")
    parser.add_argument("--version", action="store_true")
    parser.add_argument("--tray", action="store_true")
    args = parser.parse_args()
    if args.tray:
        from desktop_status import run_tray

        run_tray(bundle_root())
    elif args.backend:
        from chauffassistant.__main__ import main as backend

        sys.argv = [sys.argv[0], "local"]
        backend()
    elif args.version:
        print(load_release(bundle_root())["version"])
    elif args.windows_service:
        windows_service()
    elif args.perform_update:
        if sys.platform == "darwin":
            raise SystemExit(
                "macOS : extraire et lancer manuellement la nouvelle archive"
            )
        perform_install(bundle_root(), data_root())
    else:
        stop = threading.Event()
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: stop.set())
        # The .pkg LaunchAgent starts at every login and must not open a browser.
        if sys.platform == "darwin" and not os.environ.get("CHAUFFASSISTANT_NO_BROWSER"):
            threading.Thread(
                target=open_macos_browser, args=(stop,), daemon=True
            ).start()
        supervise(stop)


def open_macos_browser(stop):
    # A fresh launch may take a few seconds before Next listens on the local port.
    for _ in range(60):
        if stop.is_set():
            return
        try:
            with urllib.request.urlopen("http://127.0.0.1:5173", timeout=1) as response:
                if response.status == 200:
                    webbrowser.open("http://localhost:5173")
                    return
        except OSError:
            pass
        stop.wait(1)


if __name__ == "__main__":
    main()
