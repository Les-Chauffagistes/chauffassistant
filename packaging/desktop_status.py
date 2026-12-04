"""Per-session desktop indicator; never owns or stops the heating service."""

import json
import os
import subprocess
import sys
import threading
import urllib.request
import webbrowser
from pathlib import Path

SITE = "http://localhost:5173"
# Ignore proxy environment variables for checks of the local installation.
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def server_status(opener=None):
    opener = opener or HTTP.open
    try:
        with opener("http://127.0.0.1:8080/api/v1/health", timeout=2) as response:
            payload = json.load(response)
            healthy = (
                response.status == 200
                and isinstance(payload, dict)
                and payload.get("status") == "ok"
            )
        if not healthy:
            return "Serveur en erreur", "#dc2626"
    except (OSError, ValueError):
        return "Serveur arrêté ou inaccessible", "#dc2626"
    try:
        with opener("http://127.0.0.1:5173", timeout=2) as response:
            if response.status != 200:
                return "Interface indisponible", "#d97706"
    except OSError:
        return "Interface indisponible", "#d97706"
    return "Serveur opérationnel", "#16a34a"


def start_server(root):
    if sys.platform == "win32":
        import ctypes

        # Starting the system service requires an administrator's UAC approval.
        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", "sc.exe", "start ChauffAssistant", None, 0
        )
    elif sys.platform == "darwin":
        subprocess.Popen(
            [
                "/bin/launchctl",
                "bootstrap",
                f"gui/{os.getuid()}",
                str(root / "server.plist"),
            ]
        )
    else:
        subprocess.Popen(["pkexec", "systemctl", "start", "chauffassistant.service"])


def run_tray(root):
    # A second click on the shortcut must not create a second status icon.
    directory = Path.home() / ".chauffassistant"
    directory.mkdir(mode=0o700, exist_ok=True)
    with (directory / "desktop.lock").open("a+b") as lock:
        try:
            if sys.platform == "win32":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return
        _run_tray(root)


def _run_tray(root):
    # GUI imports stay lazy: headless services and Docker need neither a display
    # nor desktop dependencies. Icon.run must execute on the main macOS thread.
    import pystray
    from PIL import Image, ImageDraw

    stop = threading.Event()
    state = {"label": "Vérification du serveur…"}

    def picture(color):
        bitmap = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(bitmap)
        draw.rounded_rectangle((4, 4, 60, 60), radius=14, fill="#202820")
        draw.ellipse((20, 20, 44, 44), fill=color)
        return bitmap

    def quit_icon(icon, _item):
        stop.set()
        icon.stop()

    icon = pystray.Icon(
        "chauffassistant",
        picture("#d97706"),
        "ChauffAssistant — vérification…",
        menu=pystray.Menu(
            pystray.MenuItem(lambda _: state["label"], None, enabled=False),
            pystray.MenuItem(
                "Ouvrir ChauffAssistant", lambda: webbrowser.open(SITE), default=True
            ),
            pystray.MenuItem("Démarrer le serveur", lambda: start_server(root)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quitter l’icône", quit_icon),
        ),
    )

    def monitor():
        previous = None
        while not stop.is_set():
            status = server_status()
            if status != previous:
                state["label"], color = status
                icon.title = "ChauffAssistant — " + state["label"]
                icon.icon = picture(color)
                icon.update_menu()
                previous = status
            stop.wait(5)

    worker = threading.Thread(target=monitor, daemon=True)

    def setup(ready_icon):
        ready_icon.visible = True
        worker.start()

    try:
        icon.run(setup=setup)
    finally:
        stop.set()
        if worker.is_alive():
            worker.join(timeout=5)
