"""Opt-in signed updates for managed standalone installations only."""

import asyncio
import json
import os
from urllib.parse import urlsplit

from chauffassistant.distribution.releases import verify_file, verify_manifest, version_key
from chauffassistant.models.errors import APIError, require
from chauffassistant.repositories.storage import read_json, write_json


class Updates:
    def __init__(self, settings, version):
        self.version = version
        self.directory = settings.state_dir.parent / "updates"
        self.base = settings.update_base_url.rstrip("/")
        self.public_key = settings.update_public_key
        self.platform = settings.update_platform
        self.managed = settings.update_managed
        self.channel = settings.update_channel
        self.lock = asyncio.Lock()
        self.last = None
        self.client = None

    def status(self):
        return {
            "current_version": self.version,
            "enabled": bool(self.base and self.public_key),
            "managed": self.managed,
            "platform": self.platform,
            "channel": self.channel,
            "release": self.last,
            "available": bool(self.last and version_key(self.last["version"]) > version_key(self.version)),
            "pending_install": (self.directory / "install-request.json").exists(),
            "result": read_json(self.directory / "result.json", None),
        }

    def configured(self):
        require(
            self.base and self.public_key and self.platform,
            "Les mises à jour sont disponibles avec un installateur officiel configuré",
            409,
        )
        parsed = urlsplit(self.base)
        require(
            parsed.scheme == "https"
            and parsed.hostname
            and not parsed.username
            and not parsed.password
            and not parsed.query
            and not parsed.fragment
            and parsed.path in {"", "/"},
            "Source de mise à jour invalide",
            503,
        )

    async def check(self):
        self.configured()
        require(not self.lock.locked(), "Une opération de mise à jour est déjà en cours", 409)
        async with self.lock:
            try:
                async with asyncio.timeout(20), self.client.get(
                    self.base + "/api/releases/latest?channel=" + self.channel, allow_redirects=False
                ) as response:
                    require(
                        response.status == 200,
                        "Aucune version publiée ou serveur de versions indisponible",
                        502,
                    )
                    raw = await response.content.read(100000)
                    require(len(raw) < 100000, "Manifeste trop volumineux", 502)
                    envelope = json.loads(raw)
                release = verify_manifest(envelope, self.public_key, channel=self.channel)
                self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
                write_json(self.directory / "manifest.json", envelope)
                self.last = release
            except APIError:
                raise
            except Exception as error:
                raise APIError(
                    502, "Version non vérifiable : téléchargement ou signature invalide"
                ) from error
        return self.status()

    async def download(self):
        self.configured()
        require(not self.lock.locked(), "Une opération de mise à jour est déjà en cours", 409)
        async with self.lock:
            require(self.last is not None, "Recherchez d’abord une nouvelle version", 409)
            release = verify_manifest(
                read_json(self.directory / "manifest.json", {}), self.public_key, channel=self.channel
            )
            require(
                version_key(release["version"]) > version_key(self.version),
                "Version déjà installée ou plus ancienne",
                409,
            )
            asset = next(a for a in release["assets"] if a["platform"] == self.platform)
            path = self.directory / asset["name"]
            temporary = path.with_suffix(path.suffix + ".part")
            try:
                size = 0
                async with self.client.get(
                    f"{self.base}/api/releases/download/{release['version']}/{self.platform}",
                    allow_redirects=False,
                ) as response:
                    require(response.status == 200, "Téléchargement de l’installateur indisponible", 502)
                    with temporary.open("wb") as stream:
                        async for chunk in response.content.iter_chunked(1024 * 1024):
                            size += len(chunk)
                            require(size <= asset["size"], "Installateur trop volumineux", 502)
                            stream.write(chunk)
                        stream.flush()
                        os.fsync(stream.fileno())
                verify_file(temporary, asset)
                os.replace(temporary, path)
                write_json(
                    self.directory / "ready.json", {"version": release["version"], "platform": self.platform}
                )
            except APIError:
                raise
            except Exception as error:
                raise APIError(502, "Téléchargement interrompu ou installateur invalide") from error
            finally:
                temporary.unlink(missing_ok=True)
        return {"downloaded": True, "version": release["version"], "name": asset["name"]}

    def install(self):
        self.configured()
        require(self.managed, "Cette installation doit être mise à jour manuellement", 409)
        require(not self.lock.locked(), "Téléchargement en cours", 409)
        ready = read_json(self.directory / "ready.json", {})
        release = verify_manifest(
            read_json(self.directory / "manifest.json", {}), self.public_key, channel=self.channel
        )
        require(
            ready.get("version") == release["version"] and ready.get("platform") == self.platform,
            "Téléchargez d’abord l’installateur",
            409,
        )
        require(
            version_key(release["version"]) > version_key(self.version),
            "Retour à une ancienne version refusé",
            409,
        )
        asset = next(a for a in release["assets"] if a["platform"] == self.platform)
        verify_file(self.directory / asset["name"], asset)
        write_json(self.directory / "install-request.json", ready)
        return {
            "accepted": True,
            "version": release["version"],
            "message": "Installation demandée ; le serveur redémarrera automatiquement.",
        }
