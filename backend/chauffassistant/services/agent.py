"""Outbound cloud workers. Write intents are journaled before local execution."""

import asyncio
import base64
import json
import time
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

from chauffassistant.drivers.cloud import CloudGateway
from chauffassistant.models.errors import APIError, require
from chauffassistant.models.protocol import (
    MAX_BODY,
    MAX_RESPONSE,
    TOKEN,
    allowed,
    body_bytes,
    fingerprint,
    instant,
    now,
    stamp,
)
from chauffassistant.repositories.storage import read_json, write_json


def valid_url(value):
    try:
        parsed = urlsplit(value)
        return (
            parsed.scheme == "https"
            and parsed.hostname
            and not parsed.username
            and not parsed.password
            and not parsed.query
            and not parsed.fragment
            and parsed.path in ("", "/")
        )
    except ValueError:
        return False


def failure(identifier, status, message):
    return {
        "id": identifier,
        "status": status,
        "content_type": "application/json",
        "body": base64.b64encode(json.dumps({"error": message}).encode()).decode(),
    }


class Agent:
    def __init__(self, directory, execute, client):
        self.directory, self.dispatch, self.client = Path(directory), execute, client
        self.config = read_json(self.directory / "cloud-agent.json", {})
        self.ledger = read_json(self.directory / "cloud-ledger.json", {}) or {}
        self.gateway = CloudGateway(client)
        self.lock, self.active = asyncio.Lock(), asyncio.Lock()
        self.seen, self.error = 0, ""

    def status(self):
        return {
            "linked": bool(self.config.get("installation_id")),
            "installation_id": self.config.get("installation_id", ""),
            "url": self.config.get("url", ""),
            "connected": bool(self.config.get("installation_id")) and time.monotonic() - self.seen < 45,
            "error": self.error,
        }

    async def api(self, config, path, body=None):
        return await self.gateway.post(config, path, body)

    async def link(self, body):
        require(
            valid_url(body.get("url", ""))
            and isinstance(body.get("pairing_code"), str)
            and len(body["pairing_code"]) == 64
            and isinstance(body.get("name", ""), str)
            and len(body.get("name", "")) <= 160,
            "Adresse HTTPS et code d’association valides requis",
        )
        async with self.active:
            require(
                not self.config.get("installation_id"),
                "Dissociez cette installation avant de changer de compte",
                409,
            )
            config = {"url": body["url"].rstrip("/")}
            async with asyncio.timeout(15):
                enrolled = await self.api(
                    config,
                    "/api/v1/agent/enroll",
                    {"pairing_code": body["pairing_code"], "name": body.get("name", "")},
                )
            require(
                len(enrolled.get("installation_id", "")) == 64 and len(enrolled.get("agent_token", "")) == 64,
                "Réponse cloud invalide",
                502,
            )
            config.update(installation_id=enrolled["installation_id"], token=enrolled["agent_token"])
            write_json(self.directory / "cloud-agent.json", config)
            self.config, self.error, self.seen = config, "", 0
            return {"installation_id": config["installation_id"]}

    async def unlink(self):
        async with self.active:
            write_json(self.directory / "cloud-agent.json", {})
            self.config, self.error, self.seen = {}, "", 0
        return {"unlinked": True}

    async def execute(self, config, request):
        identifier = request.get("id", "")
        try:
            require(
                isinstance(identifier, str)
                and TOKEN.fullmatch(identifier)
                and allowed(request.get("method"), request.get("path"))
                and len(body_bytes(request)) <= MAX_BODY
                and 0 < (instant(request["deadline"]) - now()).total_seconds() <= 55,
                "Commande distante invalide ou expirée",
            )
        except (APIError, ValueError, KeyError, TypeError):
            return failure(identifier, 400, "Commande distante invalide ou expirée")
        async with self.active:
            if config != self.config:
                return failure(identifier, 410, "Installation dissociée")
            if request["method"] == "GET":
                return await self.execute_http(request)
            key = config["installation_id"] + "/" + identifier
            signature = fingerprint(request)
            previous = self.ledger.get(key)
            if previous:
                if previous["fingerprint"] != signature:
                    return failure(identifier, 409, "Identifiant déjà utilisé pour une autre action")
                return previous.get("response") or failure(
                    identifier, 409, "Résultat incertain ; vérifiez l’état avant de recommencer"
                )
            self.ledger = {
                k: v for k, v in self.ledger.items() if now() - instant(v["started"]) < timedelta(days=1)
            }
            if len(self.ledger) >= 1024:
                return failure(identifier, 429, "Journal des commandes plein")
            self.ledger[key] = {"fingerprint": signature, "started": stamp()}
            try:
                write_json(self.directory / "cloud-ledger.json", self.ledger)
            except OSError:
                self.ledger.pop(key)
                return failure(identifier, 503, "Journal indisponible ; commande non exécutée")
            response = await self.execute_http(request)
            if len(body_bytes(response)) <= 8192:
                self.ledger[key]["response"] = response
            try:
                write_json(self.directory / "cloud-ledger.json", self.ledger)
            except OSError:
                self.error = "Résultat de commande non enregistré"
            return response

    async def execute_http(self, request):
        identifier = request["id"]
        try:
            async with asyncio.timeout(max(0, (instant(request["deadline"]) - now()).total_seconds())):
                result = await self.dispatch(
                    request["method"],
                    request["path"],
                    body_bytes(request),
                    remote=True,
                    audit={"request_id": identifier, "actor": "cloud_relay", "client_ip": None},
                )
            raw = json.dumps(result, ensure_ascii=False, allow_nan=False).encode()
            if len(raw) > MAX_RESPONSE:
                return failure(identifier, 502, "Réponse trop volumineuse ; réduisez les filtres")
            return {
                "id": identifier,
                "status": 200,
                "content_type": "application/json",
                "body": base64.b64encode(raw).decode(),
            }
        except APIError as error:
            return failure(identifier, error.status, error.message)
        except TimeoutError:
            return failure(identifier, 504, "Délai dépassé ; résultat incertain, vérifiez l’état")
        except Exception:
            return failure(identifier, 500, "Exécution interrompue ; vérifiez l’état avant de recommencer")

    async def worker(self):
        while True:
            config = dict(self.config)
            if not config.get("installation_id"):
                await asyncio.sleep(1)
                continue
            try:
                request = await self.api(config, "/api/v1/agent/poll")
                if config != self.config:
                    continue
                self.seen, self.error = time.monotonic(), ""
                if request is None:
                    continue
                response = await self.execute(config, request)
                response["fingerprint"] = fingerprint(request)
                for attempt in range(3):
                    try:
                        await self.api(config, "/api/v1/agent/responses", response)
                        break
                    except (APIError, OSError, TimeoutError):
                        await asyncio.sleep(1)
            except (APIError, OSError, TimeoutError, ValueError):
                if config == self.config:
                    self.error = "Cloud inaccessible ; fonctionnement local maintenu"
                await asyncio.sleep(5)

    async def run(self):
        async with asyncio.TaskGroup() as group:
            for _ in range(4):
                group.create_task(self.worker())
