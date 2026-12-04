"""Build an onedir bundle and native installer on its actual target OS."""

import argparse
import importlib.metadata
import json
import os
import platform
import plistlib
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from chauffassistant.distribution.releases import installer_name, version_key  # noqa: E402


def run(*command, cwd=ROOT, env=None):
    subprocess.run(command, cwd=cwd, env=env, check=True)


def copy(source, target):
    shutil.copytree(
        source,
        target,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("*.map", ".env*", "test", "tests", "__pycache__"),
    )


def check_macos_crypto():
    # Python's _ssl and a dynamically linked cryptography can require different
    # OpenSSL builds under the same dylib basename. Prevent that collision.
    from cryptography.hazmat.bindings import _rust

    dependencies = subprocess.check_output(["otool", "-L", _rust.__file__], text=True)
    libraries = [
        Path(line.strip().split(" (", 1)[0]).name
        for line in dependencies.splitlines()[1:]
    ]
    if any(name.startswith(("libssl.", "libcrypto.")) for name in libraries):
        raise SystemExit(
            "macOS cryptography links to dynamic OpenSSL. Rebuild in an isolated environment "
            "with OPENSSL_STATIC=1 and without a cached cryptography wheel."
        )


def check_macos_node(node):
    # Homebrew's node is a small launcher that loads libnode and other dylibs from
    # /opt/homebrew, so a bundle built with it only runs on that machine.
    dependencies = subprocess.check_output(["otool", "-L", str(node)], text=True)
    external = [
        line.strip().split(" (", 1)[0]
        for line in dependencies.splitlines()[1:]
        if not line.strip().startswith(("/usr/lib/", "/System/Library/"))
    ]
    if external:
        raise SystemExit(
            f"{node} is not a standalone Node.js binary "
            f"({len(external)} external libraries, e.g. {', '.join(external[:3])}). "
            "Build with the official Node.js from nodejs.org, not Homebrew's."
        )


MACHO_MAGIC = {
    bytes.fromhex(magic)
    for magic in (
        "feedface",
        "feedfacf",
        "cefaedfe",
        "cffaedfe",
        "cafebabe",
        "bebafeca",
    )
}


def sign(bundle, identity, entitlements):
    """Sign every Mach-O file, deepest first so containers are sealed last."""
    binaries = []
    for path in bundle.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue
        with path.open("rb") as handle:
            if handle.read(4) in MACHO_MAGIC:
                binaries.append(path)
    adhoc = identity == "-"
    # Framework containers must be sealed after their nested binaries.
    frameworks = [
        p for p in bundle.rglob("*.framework") if p.is_dir() and not p.is_symlink()
    ]
    for path in sorted(binaries, key=lambda p: len(p.parts), reverse=True) + sorted(
        frameworks, key=lambda p: len(p.parts), reverse=True
    ):
        command = ["codesign", "--force", "--sign", identity]
        if not adhoc:
            command.extend(["--options", "runtime", "--timestamp"])
            if entitlements:
                command.extend(["--entitlements", entitlements])
        run(*command, str(path))


AGENT_ID = "fr.chauffagistes.chauffassistant"
PKG_INSTALL_DIR = "/usr/local/chauffassistant"
AGENT_PLIST = f"/Library/LaunchAgents/{AGENT_ID}.plist"
TRAY_ID = AGENT_ID + ".status"
TRAY_PLIST = f"/Library/LaunchAgents/{TRAY_ID}.plist"


def build_pkg(bundle, output, version, target, identity):
    """Wrap the bundle in a flat .pkg that registers a per-user LaunchAgent."""
    work = output / "macos-pkg"
    if work.exists():
        shutil.rmtree(work)
    app = work / "root" / PKG_INSTALL_DIR.lstrip("/")
    agents = work / "startup/Library/LaunchAgents"
    scripts = work / "scripts"
    for directory in (app.parent, agents, scripts):
        directory.mkdir(parents=True)
    # ditto keeps PyInstaller's symlinks, permissions and signatures intact.
    run("ditto", "--norsrc", "--noextattr", "--noqtn", str(bundle), str(app))
    with (app / "server.plist").open("wb") as stream:
        plistlib.dump(
            {
                "Label": AGENT_ID,
                "ProgramArguments": [f"{PKG_INSTALL_DIR}/chauffassistant"],
                "WorkingDirectory": PKG_INSTALL_DIR,
                "RunAtLoad": True,
                "KeepAlive": {"SuccessfulExit": False},
                "ThrottleInterval": 5,
                "LimitLoadToSessionType": "Aqua",
                "EnvironmentVariables": {"CHAUFFASSISTANT_NO_BROWSER": "1"},
            },
            stream,
        )
    with (app / "status.plist").open("wb") as stream:
        plistlib.dump(
            {
                "Label": TRAY_ID,
                "ProgramArguments": [f"{PKG_INSTALL_DIR}/chauffassistant", "--tray"],
                "WorkingDirectory": PKG_INSTALL_DIR,
                "RunAtLoad": True,
                "LimitLoadToSessionType": "Aqua",
            },
            stream,
        )
    shutil.copy2(app / "server.plist", agents / f"{AGENT_ID}.plist")
    shutil.copy2(app / "status.plist", agents / f"{TRAY_ID}.plist")
    launcher = work / "root/Applications/ChauffAssistant.app/Contents"
    (launcher / "MacOS").mkdir(parents=True)
    with (launcher / "Info.plist").open("wb") as stream:
        plistlib.dump(
            {
                "CFBundleIdentifier": TRAY_ID + ".launcher",
                "CFBundleName": "ChauffAssistant",
                "CFBundleExecutable": "launch",
                "CFBundlePackageType": "APPL",
                "LSUIElement": True,
            },
            stream,
        )
    (launcher / "MacOS/launch").write_text(
        f"#!/bin/sh\nexec {PKG_INSTALL_DIR}/chauffassistant --tray\n"
    )
    (launcher / "MacOS/launch").chmod(0o755)
    console_uid = "uid=$(stat -f%u /dev/console)\n"
    stop_agents = (
        "for agent_uid in $(/bin/ps -axo uid= | sort -u); do\n"
        f'  launchctl bootout "gui/$agent_uid/{AGENT_ID}" 2>/dev/null || true\n'
        f'  launchctl bootout "gui/$agent_uid/{TRAY_ID}" 2>/dev/null || true\n'
        "done\n"
    )
    expected_arm = "1" if target == "macos-arm64" else "0"
    (scripts / "preinstall").write_text(
        "#!/bin/sh\n"
        + f'if [ "$(sysctl -n hw.optional.arm64 2>/dev/null || echo 0)" != "{expected_arm}" ]; then echo "Wrong Mac architecture" >&2; exit 1; fi\n'
        + stop_agents
        + f"rm -f {AGENT_PLIST} {TRAY_PLIST}\n"
        + "exit 0\n"
    )
    (scripts / "postinstall").write_text(
        "#!/bin/sh\n"
        + console_uid
        + f'if [ "$uid" != 0 ]; then launchctl bootstrap "gui/$uid" {PKG_INSTALL_DIR}/server.plist || true; launchctl bootstrap "gui/$uid" {PKG_INSTALL_DIR}/status.plist || true; fi\n'
        "exit 0\n"
    )
    uninstall = app / "uninstall.sh"
    uninstall.write_text(
        "#!/bin/sh\nset -eu\n"
        'if [ "$(id -u)" -ne 0 ]; then exec sudo "$0"; fi\n'
        "# Données conservées : ~/Library/Application Support/ChauffAssistant\n"
        + stop_agents
        + f"rm -f {AGENT_PLIST} {TRAY_PLIST}\n"
        f"rm -rf {PKG_INSTALL_DIR} /Applications/ChauffAssistant.app\n"
        f"pkgutil --forget {AGENT_ID}.startup >/dev/null 2>&1 || true\n"
        f"pkgutil --forget {AGENT_ID} >/dev/null 2>&1 || true\n"
    )
    for script in (scripts / "preinstall", scripts / "postinstall", uninstall):
        script.chmod(0o755)
    component = work / "component.pkg"
    run(
        "pkgbuild",
        "--root",
        str(work / "root"),
        "--identifier",
        AGENT_ID,
        "--version",
        version.split("-")[0],
        "--ownership",
        "recommended",
        "--scripts",
        str(scripts),
        str(component),
    )
    run(
        "pkgbuild",
        "--root",
        str(work / "startup"),
        "--identifier",
        AGENT_ID + ".startup",
        "--version",
        version.split("-")[0],
        "--ownership",
        "recommended",
        str(work / "startup.pkg"),
    )
    distribution = work / "distribution.xml"
    distribution.write_text(f"""<?xml version="1.0" encoding="utf-8"?>
<installer-gui-script minSpecVersion="1">
  <title>ChauffAssistant</title>
  <options customize="always" require-scripts="false"/>
  <choices-outline><line choice="core"/><line choice="startup"/></choices-outline>
  <choice id="core" title="ChauffAssistant" visible="false" enabled="false" selected="true">
    <pkg-ref id="{AGENT_ID}"/>
  </choice>
  <choice id="startup" title="Lancer ChauffAssistant et son icône à l’ouverture de session" start_selected="true">
    <pkg-ref id="{AGENT_ID}.startup"/>
  </choice>
  <pkg-ref id="{AGENT_ID}" version="{version.split("-")[0]}">component.pkg</pkg-ref>
  <pkg-ref id="{AGENT_ID}.startup" version="{version.split("-")[0]}">startup.pkg</pkg-ref>
</installer-gui-script>
""")
    package = output / installer_name(version, target)
    command = [
        "productbuild",
        "--distribution",
        str(distribution),
        "--package-path",
        str(work),
    ]
    if identity:
        command.extend(["--sign", identity])
    run(*command, str(package))
    return package


def build_deb(bundle, output, version):
    """Write a Debian package with debconf startup preferences."""
    package = output / "deb"
    if package.exists():
        shutil.rmtree(package)
    copy(bundle, package / "opt/chauffassistant")
    control = package / "DEBIAN"
    control.mkdir(parents=True)
    debversion = version.replace("-dev.", "~dev.")
    (control / "control").write_text(
        f"Package: chauffassistant\nVersion: {debversion}\nArchitecture: amd64\nMaintainer: Les Chauffagistes\nDepends: libc6 (>= 2.35), libstdc++6, libgcc-s1, libudev1, systemd, debconf (>= 0.5) | debconf-2.0\nDescription: ChauffAssistant local heating server\n"
    )
    for folder in ("usr/share/applications", "etc/xdg/autostart"):
        destination = package / folder
        destination.mkdir(parents=True)
        shutil.copy2(ROOT / "packaging/chauffassistant.desktop", destination)
    (control / "templates").write_text("""Template: chauffassistant/serverstartup
Type: boolean
Default: true
Description: Lancer le serveur ChauffAssistant au démarrage ?
 Le serveur fonctionne sans navigateur ouvert.

Template: chauffassistant/traystartup
Type: boolean
Default: true
Description: Afficher l'icône ChauffAssistant à l'ouverture de session ?
 L'icône permet de voir l'état et d'ouvrir l'interface sur les bureaux compatibles.
""")
    (control / "config").write_text("""#!/bin/sh
set -e
. /usr/share/debconf/confmodule
db_input medium chauffassistant/serverstartup || true
db_input medium chauffassistant/traystartup || true
db_go || true
""")
    unit = package / "lib/systemd/system"
    unit.mkdir(parents=True)
    shutil.copy2(ROOT / "packaging/chauffassistant.service", unit)
    (control / "preinst").write_text(
        "#!/bin/sh\nset -e\nif [ -d /run/systemd/system ]; then systemctl stop chauffassistant.service || true; fi\n"
    )
    (control / "postinst").write_text("""#!/bin/sh
set -e
. /usr/share/debconf/confmodule
getent passwd chauffassistant >/dev/null || useradd --system --home-dir /var/lib/chauffassistant --create-home --shell /usr/sbin/nologin chauffassistant
getent group dialout >/dev/null && usermod -a -G dialout chauffassistant || true
mkdir -p /var/lib/chauffassistant /var/cache/chauffassistant-installer
chown chauffassistant:chauffassistant /var/lib/chauffassistant
chmod 700 /var/cache/chauffassistant-installer
db_get chauffassistant/traystartup
if [ "$RET" = true ]; then hidden=false; else hidden=true; fi
sed -i '/^Hidden=/d' /etc/xdg/autostart/chauffassistant.desktop
printf '\\nHidden=%s\\n' "$hidden" >> /etc/xdg/autostart/chauffassistant.desktop
if [ -d /run/systemd/system ]; then
  systemctl daemon-reload
  db_get chauffassistant/serverstartup
  if [ "$RET" = true ]; then systemctl enable chauffassistant.service; else systemctl disable chauffassistant.service; fi
  systemctl restart chauffassistant.service
fi
""")
    (control / "prerm").write_text(
        "#!/bin/sh\nset -e\nif [ -d /run/systemd/system ]; then systemctl stop chauffassistant.service || true; fi\n"
    )
    (control / "postrm").write_text(
        "#!/bin/sh\nset -e\nif [ -d /run/systemd/system ]; then systemctl daemon-reload; fi\n# Persistent user data intentionally retained.\n"
    )
    for name in ("config", "preinst", "postinst", "prerm", "postrm"):
        (control / name).chmod(0o755)
    run(
        "dpkg-deb",
        "--root-owner-group",
        "--build",
        str(package),
        str(output / installer_name(version, "linux-x64")),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument(
        "--public-key", default=os.environ.get("RELEASE_PUBLIC_KEY", "")
    )
    parser.add_argument(
        "--base-url",
        default=os.environ.get("RELEASE_BASE_URL", ""),
    )
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument(
        "--sign-identity",
        default=os.environ.get("MACOS_SIGN_IDENTITY", "-"),
        help="macOS codesign identity; '-' (default) signs ad-hoc",
    )
    parser.add_argument("--entitlements", default=os.environ.get("MACOS_ENTITLEMENTS"))
    parser.add_argument(
        "--installer-sign-identity",
        default=os.environ.get("MACOS_INSTALLER_SIGN_IDENTITY"),
        help="'Developer ID Installer' identity; the .pkg is left unsigned without it",
    )
    args = parser.parse_args()
    version_key(args.version)
    machine = platform.machine().lower()
    macos = sys.platform == "darwin"
    windows = sys.platform == "win32"
    if macos:
        check_macos_crypto()
        check_macos_node(Path(shutil.which("node")))
    if machine not in {"amd64", "x86_64"} and not (macos and machine == "arm64"):
        raise SystemExit("Supported: Windows/Linux x64 and macOS Intel/Apple Silicon")
    target = (
        ("macos-arm64" if machine == "arm64" else "macos-x64")
        if macos
        else "windows-x64"
        if windows
        else "linux-x64"
    )
    output = ROOT / "artifacts/distribution"
    output.mkdir(parents=True, exist_ok=True)
    build = output / "work"
    bundle = output / "bundle"
    if bundle.exists():
        shutil.rmtree(bundle)
    if not args.skip_build:
        # Build the frontend in an isolated copy, never overwrite the running local UI.
        ui = build / "frontend"
        if ui.exists():
            shutil.rmtree(ui)
        shutil.copytree(
            ROOT / "frontend",
            ui,
            ignore=shutil.ignore_patterns(
                "node_modules",
                ".next",
                "dist",
                "test-results",
                "playwright-report",
                "*.tsbuildinfo",
                ".env*",
            ),
        )
        npm = shutil.which("npm.cmd" if windows else "npm")
        run(npm, "ci", cwd=ui)
        for filename in ("package.json", "package-lock.json"):
            path = ui / filename
            doc = json.loads(path.read_text())
            doc["version"] = args.version
            if "packages" in doc:
                doc["packages"][""]["version"] = args.version
            path.write_text(json.dumps(doc))
        run(
            npm,
            "run",
            "build",
            cwd=ui,
            env={**os.environ, "NEXT_TELEMETRY_DISABLED": "1"},
        )
        zigbee = build / "zigbee"
        zigbee.mkdir(parents=True, exist_ok=True)
        for path in (ROOT / "zigbee").iterdir():
            if path.suffix in {".mjs", ".json"}:
                shutil.copy2(path, zigbee / path.name)
        run(npm, "ci", "--omit=dev", cwd=zigbee)
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--name",
        "chauffassistant",
        "--distpath",
        str(output / "frozen"),
        "--workpath",
        str(build / "pyinstaller"),
        "--specpath",
        str(build),
        "--paths",
        str(ROOT / "backend"),
        "--paths",
        str(ROOT / "packaging"),
        "--collect-all",
        "chauff_cmn",
        "--collect-all",
        "amqtt",
        "--collect-submodules",
        "chauffassistant",
        "--collect-all",
        "opentelemetry",
        "--collect-all",
        "pydantic",
        "--collect-all",
        "cryptography",
        "--collect-submodules",
        "pystray",
    ]
    if sys.platform == "linux":
        command.extend(
            [
                "--hidden-import",
                "gi.repository.AyatanaAppIndicator3",
                "--hidden-import",
                "gi.repository.Gtk",
            ]
        )
    if windows:
        for module in (
            "servicemanager",
            "win32service",
            "win32serviceutil",
            "win32timezone",
            "pywintypes",
            "win32job",
            "win32api",
            "win32security",
        ):
            command.extend(["--hidden-import", module])
    command.append(str(ROOT / "packaging/entry.py"))
    run(*command, env={**os.environ, "PYSTRAY_BACKEND": "dummy"})
    shutil.copytree(output / "frozen/chauffassistant", bundle, symlinks=True)
    if windows:
        # Separate GUI executable lets Restart Manager close only the indicator,
        # leaving the service/update helper under the installer's control.
        status_command = command[:-1].copy()
        status_command[status_command.index("--name") + 1] = "chauffassistant-status"
        status_command.extend(["--windowed", str(ROOT / "packaging/status_entry.py")])
        run(*status_command, env={**os.environ, "PYSTRAY_BACKEND": "dummy"})
        copy(output / "frozen/chauffassistant-status", bundle)
    copy(build / "frontend/.next/standalone", bundle / "frontend")
    copy(build / "zigbee", bundle / "zigbee")
    node = Path(shutil.which("node"))
    destination = bundle / "node" / ("node.exe" if windows else "bin/node")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(node, destination)
    notices = bundle / "licenses"
    notices.mkdir()
    inventory = []
    for dist in importlib.metadata.distributions():
        inventory.append(f"{dist.metadata['Name']} {dist.version}")
        for file in dist.files or []:
            if ".dist-info/" in str(file) and any(
                x in file.name.lower() for x in ("license", "copying", "notice")
            ):
                source = Path(dist.locate_file(file))
                if source.is_file():
                    shutil.copy2(
                        source, notices / (dist.metadata["Name"] + "-" + file.name)
                    )
    (notices / "python-packages.txt").write_text("\n".join(sorted(inventory)))
    python_license = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
    if python_license.exists():
        shutil.copy2(python_license, notices / "Python-LICENSE.txt")
    for candidate in (node.parent / "LICENSE", node.parent.parent / "LICENSE"):
        if candidate.exists():
            shutil.copy2(candidate, notices / "node-LICENSE")
            break
    metadata = {
        "version": args.version,
        "revision": args.revision,
        "platform": target,
        "channel": "preview" if "-" in args.version else "stable",
        "base_url": args.base_url,
        "public_key": args.public_key,
    }
    (bundle / "distribution.json").write_text(json.dumps(metadata))
    executable = bundle / ("chauffassistant.exe" if windows else "chauffassistant")
    if macos:
        sign(bundle, args.sign_identity, args.entitlements)
        run("codesign", "--verify", "--strict", str(executable))
    run(str(executable), "--version")
    if windows:
        compiler = (
            shutil.which("ISCC.exe") or "C:/Program Files (x86)/Inno Setup 6/ISCC.exe"
        )
        run(
            compiler,
            f"/DAppVersion={args.version}",
            f"/DFileVersion={args.version.split('-')[0]}.0",
            f"/DBundleDir={bundle}",
            str(ROOT / "packaging/windows.iss"),
        )
    elif macos:
        print(
            build_pkg(
                bundle,
                output,
                args.version,
                target,
                args.installer_sign_identity,
            )
        )
    else:
        if sys.platform != "linux":
            raise SystemExit("Build Linux on Linux")
        build_deb(bundle, output, args.version)
    print(output / installer_name(args.version, target))


if __name__ == "__main__":
    main()
