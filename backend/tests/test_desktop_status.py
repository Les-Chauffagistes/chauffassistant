import importlib.util
import io
import plistlib
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.error import HTTPError

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "backend,interface,expected",
    [
        (b'{"status":"ok"}', 200, "Serveur opérationnel"),
        (b'{"status":"failed"}', 200, "Serveur en erreur"),
        (b"[]", 200, "Serveur en erreur"),
        (b"bad json", 200, "Serveur arrêté ou inaccessible"),
        (None, 200, "Serveur arrêté ou inaccessible"),
        (b'{"status":"ok"}', 503, "Interface indisponible"),
    ],
)
def test_status_requires_both_api_and_frontend(backend, interface, expected):
    desktop = load("desktop_status_test", "packaging/desktop_status.py")

    def opener(url, timeout):
        assert timeout == 2
        if url.endswith("/api/v1/health"):
            if backend is None:
                raise OSError("connection refused")
            response = io.BytesIO(backend)
            response.status = 200
            return response
        assert url == "http://127.0.0.1:5173"
        if interface != 200:
            raise HTTPError(url, interface, "unavailable", {}, None)
        response = io.BytesIO(b"page")
        response.status = interface
        return response

    assert desktop.server_status(opener)[0] == expected


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file lock")
def test_second_shortcut_does_not_create_another_indicator(tmp_path, monkeypatch):
    desktop = load("desktop_lock_test", "packaging/desktop_status.py")
    monkeypatch.setattr(desktop.Path, "home", lambda: tmp_path)
    calls = []

    def run(root):
        calls.append(root)
        desktop.run_tray(root)

    monkeypatch.setattr(desktop, "_run_tray", run)
    desktop.run_tray(tmp_path)
    assert calls == [tmp_path]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX installer scripts")
def test_macos_installer_has_optional_login_components(tmp_path, monkeypatch):
    build = load("desktop_build_test", "scripts/distribution/build.py")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "chauffassistant").touch()

    def run(*command, **_kwargs):
        if command[0] == "ditto":
            shutil.copytree(command[-2], command[-1])

    monkeypatch.setattr(build, "run", run)
    build.build_pkg(bundle, tmp_path, "0.2.1", "macos-arm64", None)
    work = tmp_path / "macos-pkg"
    root = work / "root"
    assert not (root / "Library/LaunchAgents").exists()
    tree = ET.parse(work / "distribution.xml")
    choice = tree.find(".//choice[@id='startup']")
    assert choice.attrib["start_selected"] == "true"
    assert tree.find(".//choice[@id='core']").attrib["selected"] == "true"
    agents = work / "startup/Library/LaunchAgents"
    status = plistlib.loads((agents / f"{build.TRAY_ID}.plist").read_bytes())
    assert status["ProgramArguments"][-1] == "--tray"
    assert "KeepAlive" not in status  # Quitting the icon must keep it closed.
    app = root / "usr/local/chauffassistant"
    assert plistlib.loads((app / "server.plist").read_bytes())["KeepAlive"]
    for script in [*(work / "scripts").iterdir(), app / "uninstall.sh"]:
        subprocess.run(["sh", "-n", str(script)], check=True)


@pytest.mark.skipif(sys.platform == "win32", reason="Linux deployment script")
def test_docker_setup_preserves_existing_configuration(tmp_path):
    source = ROOT / "packaging/docker"
    shutil.copytree(source, tmp_path, dirs_exist_ok=True)
    subprocess.run(["sh", str(tmp_path / "setup.sh")], check=True)
    original = (tmp_path / ".env").read_bytes()
    assert b"COMPOSE_FILE=" not in original
    assert (tmp_path / ".env").stat().st_mode & 0o777 == 0o600
    result = subprocess.run(["sh", str(tmp_path / "setup.sh")], capture_output=True)
    assert result.returncode == 1
    assert (tmp_path / ".env").read_bytes() == original


@pytest.mark.skipif(sys.platform == "win32", reason="Linux deployment script")
def test_docker_usb_setup_selects_device_and_actual_group(tmp_path):
    source = ROOT / "packaging/docker"
    shutil.copytree(source, tmp_path, dirs_exist_ok=True)
    # Fake only host-device lookups; exercise the real shell script and .env output.
    commands = tmp_path / "commands"
    commands.mkdir()
    script = (tmp_path / "setup.sh").read_text().replace('[ ! -c "$device" ]', "[ ! -c /dev/null ]")
    (tmp_path / "setup.sh").write_text(script)
    stat = commands / "stat"
    stat.write_text("#!/bin/sh\nprintf '42\\n'\n")
    stat.chmod(0o755)
    uname = commands / "uname"
    uname.write_text("#!/bin/sh\nprintf 'Linux\\n'\n")
    uname.chmod(0o755)
    import os

    subprocess.run(
        ["sh", str(tmp_path / "setup.sh"), "/dev/serial/by-id/test-dongle"],
        env={**os.environ, "PATH": f"{commands}:{os.environ['PATH']}"},
        check=True,
    )
    env = (tmp_path / ".env").read_text()
    assert env.count("\nZIGBEE_DEVICE=") == 1
    assert "ZIGBEE_GID=42" in env
    assert "COMPOSE_FILE=compose.yaml:compose.zigbee.yaml" in env


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX installer scripts")
def test_linux_startup_choices_and_generated_scripts(tmp_path, monkeypatch):
    build = load("desktop_deb_test", "scripts/distribution/build.py")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    monkeypatch.setattr(build, "run", lambda *_args: None)
    build.build_deb(bundle, tmp_path, "0.2.1")
    control = tmp_path / "deb/DEBIAN"
    for name in ("config", "preinst", "postinst", "prerm", "postrm"):
        subprocess.run(["sh", "-n", str(control / name)], check=True)
    assert "chauffassistant/serverstartup" in (control / "templates").read_text()
    assert "chauffassistant/traystartup" in (control / "templates").read_text()
    postinstall = (control / "postinst").read_text()
    assert "systemctl disable chauffassistant.service" in postinstall
    assert "Hidden=%s" in postinstall
    assert (tmp_path / "deb/usr/share/applications/chauffassistant.desktop").is_file()


def test_indicator_menu_opens_site_and_quits_independently(tmp_path, monkeypatch):
    import threading

    pytest.importorskip("PIL")
    monkeypatch.setenv("PYSTRAY_BACKEND", "dummy")
    pystray = pytest.importorskip("pystray")
    desktop = load("desktop_menu_test", "packaging/desktop_status.py")
    opened = []
    starts = []
    updated = threading.Event()
    monkeypatch.setattr(desktop, "server_status", lambda: ("Serveur opérationnel", "#16a34a"))
    monkeypatch.setattr(desktop.webbrowser, "open", opened.append)
    monkeypatch.setattr(desktop, "start_server", starts.append)

    class Icon:
        def __init__(self, _name, bitmap, title, menu):
            assert bitmap.size == (64, 64)
            self.menu = menu
            self.title = title
            self.stopped = False

        def update_menu(self):
            updated.set()

        def stop(self):
            self.stopped = True

        def run(self, setup):
            setup(self)
            assert updated.wait(3)
            assert "Serveur opérationnel" in self.title
            items = {str(item): item for item in self.menu}
            assert not items["Serveur opérationnel"].enabled
            items["Ouvrir ChauffAssistant"](self)
            assert opened == [desktop.SITE]
            items["Démarrer le serveur"](self)
            assert starts == [tmp_path]
            items["Quitter l’icône"](self)
            assert self.stopped
            assert starts == [tmp_path]  # Quit never sends a service command.

    monkeypatch.setattr(pystray, "Icon", Icon)
    desktop._run_tray(tmp_path)
