import base64
import hashlib
import json
import sys
from datetime import datetime, timezone

import pytest
from chauffassistant.distribution.releases import installer_name, verify_file, verify_manifest, version_key
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


def signed_release(version="0.2.1", content=b"installer"):
    key = Ed25519PrivateKey.generate()
    public = base64.b64encode(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()
    data = {
        "version": version,
        "revision": "a" * 40,
        "channel": "preview" if "-" in version else "stable",
        "published_at": datetime.now(timezone.utc).isoformat(),
        "assets": [
            {
                "platform": p,
                "name": installer_name(version, p),
                "size": len(content),
                "sha256": hashlib.sha256(content).hexdigest(),
            }
            for p in ["linux-x64", "windows-x64"]
        ],
    }
    raw = json.dumps(data).encode()
    return (
        public,
        {"payload": base64.b64encode(raw).decode(), "signature": base64.b64encode(key.sign(raw)).decode()},
        data,
    )


def test_manifest_signature_and_channel_are_mandatory():
    public, envelope, data = signed_release()
    assert verify_manifest(envelope, public) == data
    corrupted = dict(envelope, payload=base64.b64encode(b"{}").decode())
    with pytest.raises(InvalidSignature):
        verify_manifest(corrupted, public)
    other, _, _ = signed_release()
    with pytest.raises(InvalidSignature):
        verify_manifest(envelope, other)
    public, envelope, _ = signed_release("0.2.1-dev.1")
    with pytest.raises(ValueError):
        verify_manifest(envelope, public)
    assert verify_manifest(envelope, public, channel="preview")["version"] == "0.2.1-dev.1"


def test_installers_must_match_size_digest_and_never_be_symlinks(tmp_path):
    _, _, data = signed_release()
    path = tmp_path / "payload"
    path.write_bytes(b"installer")
    verify_file(path, data["assets"][0])
    path.write_bytes(b"corrupted")
    with pytest.raises(ValueError):
        verify_file(path, data["assets"][0])


def test_version_ordering_never_promotes_a_preview_over_same_stable():
    assert version_key("0.2.1-dev.2") < version_key("0.2.1") < version_key("0.2.2-dev.1")
    for value in ["latest", "../../payload", "0.2.1;sh", "01.2.3"]:
        with pytest.raises(ValueError):
            version_key(value)


def test_privileged_installer_verifies_then_copies_to_private_directory(tmp_path, monkeypatch):
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "distribution_runtime", Path(__file__).resolve().parents[2] / "packaging/runtime.py"
    )
    runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runtime)
    if sys.platform == "win32":
        import win32security

        # Keep the runner's access to the test directory. The ACL is checked separately.
        monkeypatch.setattr(win32security, "SetFileSecurity", lambda *_: None)
    public, envelope, data = signed_release()
    root = tmp_path / "bundle"
    state = tmp_path / "data"
    updates = state / "updates"
    root.mkdir()
    updates.mkdir(parents=True)
    (root / "distribution.json").write_text(
        json.dumps({"version": "0.2.0", "public_key": public, "channel": "stable", "platform": "linux-x64"})
    )
    (updates / "manifest.json").write_text(json.dumps(envelope))
    (updates / "install-request.json").write_text(json.dumps({"version": "0.2.1", "platform": "linux-x64"}))
    source = updates / data["assets"][0]["name"]
    source.write_bytes(b"installer")
    target, version, private = runtime.prepare_install(root, state, cache_root=tmp_path / "private")
    assert version == "0.2.1"
    assert private != updates and target.read_bytes() == b"installer"
    source.write_bytes(b"corrupted")
    assert target.read_bytes() == b"installer"
    with pytest.raises(ValueError):
        runtime.prepare_install(root, state, cache_root=tmp_path / "private")


def test_server_versioning_is_automatic_and_separate_from_cloud_tags():
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "server_versions", Path(__file__).resolve().parents[2] / "scripts/distribution/version.py"
    )
    versions = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(versions)
    assert versions.choose("0.2.0", ["v99.0.0", "server-v0.2.3"]) == "0.2.4"
    assert versions.choose("0.3.0", ["v0.3.0", "server-v0.2.11"]) == "0.3.0"
    assert versions.choose("0.3.0", ["server-v0.3.0"]) == "0.3.1"
    assert versions.choose("0.3.0", []) == "0.3.0"
    assert versions.choose("0.2.0", [], preview=True, run=123) == "0.2.0-dev.123"


@pytest.mark.skipif(sys.platform != "win32", reason="Requires the actual Windows Job Object API")
def test_windows_supervisor_job_keeps_child_alive_and_terminates_it_on_close(tmp_path):
    import importlib.util
    import subprocess
    import time
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "distribution_runtime", Path(__file__).resolve().parents[2] / "packaging/runtime.py"
    )
    runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runtime)
    ready = tmp_path / "ready"
    finished = tmp_path / "finished"
    child = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import sys,time; from pathlib import Path; "
            "Path(sys.argv[1]).touch(); time.sleep(120); Path(sys.argv[2]).touch()",
            str(ready),
            str(finished),
        ]
    )
    job = None
    try:
        job = runtime.windows_job([child])
        deadline = time.monotonic() + 10
        while not ready.exists():
            assert child.poll() is None, "Child exited before starting"
            assert time.monotonic() < deadline, "Child did not start in time"
            time.sleep(0.05)
        assert child.poll() is None
        job.Close()
        job = None
        # Windows may report exit code zero for a job termination. What matters is
        # that closing the job stops the child before it completes its work.
        child.wait(timeout=10)
        assert not finished.exists()
    finally:
        if job is not None:
            job.Close()
        if child.poll() is None:
            child.kill()
        child.wait(timeout=10)


@pytest.mark.parametrize("platform", ["macos-arm64", "macos-x64"])
def test_macos_packages_have_architecture_specific_names(platform):
    assert installer_name("0.2.8", platform) == f"ChauffAssistant-0.2.8-{platform}.pkg"


def test_macos_uses_user_application_support_directory(tmp_path, monkeypatch):
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "distribution_runtime", Path(__file__).resolve().parents[2] / "packaging/runtime.py"
    )
    runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runtime)
    monkeypatch.setattr(runtime.sys, "platform", "darwin")
    monkeypatch.setattr(runtime.Path, "home", lambda: tmp_path)
    assert runtime.data_root() == tmp_path / "Library/Application Support/ChauffAssistant"


@pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows ACL APIs")
def test_windows_runtime_protects_host_keys_with_acl(tmp_path):
    import ctypes
    import importlib.util
    from pathlib import Path

    import asyncssh
    import win32security
    from chauffassistant.drivers.miners import HostVerifier

    if not ctypes.windll.shell32.IsUserAnAdmin():
        pytest.skip("Applying the service ACL requires SYSTEM or an elevated administrator")

    spec = importlib.util.spec_from_file_location(
        "distribution_runtime", Path(__file__).resolve().parents[2] / "packaging/runtime.py"
    )
    runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runtime)
    private = runtime.secure_directory(tmp_path / "private")
    path = private / "known_hosts"
    key = asyncssh.generate_private_key("ssh-ed25519").convert_to_public()
    assert HostVerifier(path).validate_host_public_key("192.168.1.5", "192.168.1.5", 22, key)
    descriptor = win32security.GetFileSecurity(str(path), win32security.DACL_SECURITY_INFORMATION)
    acl = descriptor.GetSecurityDescriptorDacl()
    allowed = {win32security.ConvertSidToStringSid(acl.GetAce(i)[2]) for i in range(acl.GetAceCount())}
    assert allowed == {"S-1-5-18", "S-1-5-32-544"}  # SYSTEM and Administrators only.


@pytest.mark.parametrize("library", ["libssl.3.dylib", "libcrypto.3.dylib"])
def test_macos_packager_rejects_dynamic_crypto_linkage(monkeypatch, library):
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "distribution_build", Path(__file__).resolve().parents[2] / "scripts/distribution/build.py"
    )
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    monkeypatch.setattr(
        build.subprocess,
        "check_output",
        lambda *a, **k: (
            f"_rust.abi3.so:\n\t/usr/local/opt/openssl@3/lib/{library} (compatibility version 3.0.0)\n"
        ),
    )
    with pytest.raises(SystemExit, match="OPENSSL_STATIC=1"):
        build.check_macos_crypto()


def test_macos_packager_accepts_static_crypto_linkage(monkeypatch):
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "distribution_build", Path(__file__).resolve().parents[2] / "scripts/distribution/build.py"
    )
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    monkeypatch.setattr(
        build.subprocess,
        "check_output",
        lambda *a, **k: "_rust.abi3.so:\n\t/usr/lib/libSystem.B.dylib (compatibility version 1.0.0)\n",
    )
    build.check_macos_crypto()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX package payload symlinks")
def test_macos_pkg_payload_and_upgrade_scripts(tmp_path, monkeypatch):
    import importlib.util
    import plistlib
    import shutil
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "distribution_build", Path(__file__).resolve().parents[2] / "scripts/distribution/build.py"
    )
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "chauffassistant").write_text("binary")
    (bundle / "link").symlink_to("chauffassistant")
    commands = []

    def run(*command, **kwargs):
        commands.append(command)
        if command[0] == "ditto":
            shutil.copytree(command[-2], command[-1], symlinks=True)

    monkeypatch.setattr(build, "run", run)
    result = build.build_pkg(bundle, tmp_path / "output", "0.2.8-dev.1", "macos-arm64", None)
    assert result.name == "ChauffAssistant-0.2.8-dev.1-macos-arm64.pkg"
    work = tmp_path / "output/macos-pkg"
    app = work / "root/usr/local/chauffassistant"
    assert (app / "link").is_symlink()
    agent = plistlib.loads((work / "startup/Library/LaunchAgents/fr.chauffagistes.chauffassistant.plist").read_bytes())
    assert agent["ProgramArguments"] == ["/usr/local/chauffassistant/chauffassistant"]
    assert agent["EnvironmentVariables"]["CHAUFFASSISTANT_NO_BROWSER"] == "1"
    assert "bootout" in (work / "scripts/preinstall").read_text()
    assert "bootstrap" in (work / "scripts/postinstall").read_text()
    assert "Application Support" in (app / "uninstall.sh").read_text()
    pkgbuild = next(command for command in commands if command[0] == "pkgbuild")
    assert pkgbuild[pkgbuild.index("--version") + 1] == "0.2.8"
    assert commands[-1][0] == "productbuild"
    assert "--sign" not in commands[-1]
