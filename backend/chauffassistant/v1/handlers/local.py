"""Local HTTP and relay adapters; both invoke the same application services."""

import asyncio
import ipaddress
import json
import re
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

from aiohttp import web
from chauff_cmn.logging import logger as log

from chauffassistant.models.errors import APIError, require
from chauffassistant.models.protocol import instant, now
from chauffassistant.services.local_auth import COOKIE, SESSION_SECONDS

from .audit import context, parameters
from .origin import same_origin


class LocalHandlers:
    def __init__(self, service):
        self.service = service

    async def dispatch(self, method, path, raw=b"", *, remote=False, audit=None):
        parsed = urlsplit(path)
        route = parsed.path
        query = {k: v[-1] for k, v in parse_qs(parsed.query).items()}
        body = {}
        status = 200
        try:
            if raw:
                try:
                    body = json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
                except (ValueError, UnicodeError):
                    raise APIError(400, "JSON invalide") from None
                require(isinstance(body, dict), "JSON invalide")
            if remote:
                require(not route.startswith("/api/v1/auth"), "Compte local inaccessible via le cloud", 403)
                require(
                    self.service.auth.configured and not self.service.auth.enabled,
                    "Accès cloud indisponible lorsque le compte local est activé",
                    403,
                )
            if remote and route.startswith("/api/v1/updates"):
                raise APIError(403, "Mise à jour indisponible via le relais cloud")
            return await self.route(method, route, query, body)
        except APIError as error:
            status = error.status
            raise
        except BaseException:
            status = 503
            raise
        finally:
            self.audit_command(method, route, body if isinstance(body, dict) else {}, status, remote, audit)

    def audit_command(self, method, route, body, status, remote=False, audit=None):
        if method in {"GET", "HEAD", "OPTIONS"}:
            return
        parts = route.strip("/").split("/")
        identifier, kind = "installation", "installation"
        if len(parts) >= 5 and parts[2] in {"devices", "sensors"}:
            identifier, kind = parts[3], "miner" if parts[2] == "devices" else "sensor"
        data = {
            "http_status": status,
            "method": method,
            "path": route,
            "source": "cloud" if remote else "local",
            "actor": "cloud_relay" if remote else "unauthenticated_local",
            "client_ip": None,
            **(audit or {}),
            "parameters": parameters(route, body),
        }
        log.bind(**data, equipment_id=identifier).info("api_command")
        try:
            self.service.installation.append(
                [
                    {
                        "id": identifier,
                        "kind": kind,
                        "name": identifier,
                        "action": method + " " + parts[-1],
                        "data": data,
                    }
                ]
            )
        except OSError:
            log.bind(request_id=data.get("request_id")).exception("audit persistence failed")

    async def route(self, method, route, query, body):
        if route.startswith("/api/v1/sensor-sources"):
            return await self.source_route(method, route, body)
        if method == "DELETE" and (match := re.fullmatch(r"/api/v1/sensors/([^/]+)", route)):
            result = await self.service.sensors.remove(match[1])
            self.remove_sensor_assignments({match[1]})
            return result
        if method == "GET":
            if route == "/api/v1/updates":
                return self.service.updates.status()

            if route == "/api/v1/health":
                return {
                    "status": "ok",
                    "mode": "local",
                    "storage": "local",
                    "version": self.service.version,
                    "revision": self.service.revision,
                }
            if route == "/api/v1/devices/discovery":
                return self.service.devices.discovery_status()
            if route == "/api/v1/devices":
                return await self.service.devices.list()
            if route == "/api/v1/rooms":
                return []
            if route == "/api/v1/installation":
                return self.service.installation.layout
            if route == "/api/v1/history":
                try:
                    since = instant(query["since"]) if "since" in query else now() - timedelta(hours=24)
                except ValueError:
                    raise APIError(400, "Date invalide") from None
                return self.service.installation.history(
                    since,
                    {
                        k: query.get(q, "")
                        for k, q in [
                            ("id", "id"),
                            ("kind", "kind"),
                            ("house_id", "house"),
                            ("room_id", "room"),
                        ]
                    },
                )
            if route == "/api/v1/sensors":
                return self.service.sensors.list()
            if route == "/api/v1/zigbee/status":
                return self.service.sensors.status()
            if route == "/api/v1/zigbee/coordinator":
                return self.service.sensors.coordinator()
            if route == "/api/v1/heating":
                return {"config": self.service.heating.config, "zones": self.service.heating.states}
            if route == "/api/v1/heating/locations":
                return await self.service.weather.locations(query.get("q", ""))
            if route == "/api/v1/pools":
                return self.service.devices.pool_settings()
            if route == "/api/v1/cloud":
                require(self.service.agent, "Agent cloud indisponible ; la régulation locale continue", 503)
                return self.service.agent.status()
            match = re.fullmatch(r"/api/v1/devices/([^/]+)/(presets|preset-editor)", route)
            if match:
                return await self.service.devices.presets(
                    match[1], None if match[2] == "presets" else query.get("preset", "")
                )
        if method == "PUT":
            if route == "/api/v1/installation":
                return self.service.installation.save(body)
            if route == "/api/v1/heating":
                return await self.service.heating.save(body)
            if route == "/api/v1/pools":
                return self.service.devices.save_pools(body)
            if route == "/api/v1/zigbee/coordinator":
                return await self.service.sensors.save_coordinator(body)
            match = re.fullmatch(r"/api/v1/sensors/([^/]+)/(name|switch)", route)
            if match:
                if match[2] == "name":
                    require(not body.keys() - {"name"})
                    return await self.service.sensors.rename(match[1], body.get("name"))
                require(not body.keys() - {"state"})
                return await self.service.sensors.switch(match[1], body.get("state"))
            match = re.fullmatch(r"/api/v1/devices/([^/]+)/([^/]+)", route)
            if match:
                return await self.service.devices.command(match[1], match[2], body)
        if method == "POST":
            if route == "/api/v1/updates/check":
                return await self.service.updates.check()
            if route == "/api/v1/updates/download":
                return await self.service.updates.download()
            if route == "/api/v1/updates/install":
                return self.service.updates.install()

            if route == "/api/v1/devices/discovery":
                require(not body.keys() - {"host"})
                return self.service.devices.start_discovery(body.get("host"))
            if route == "/api/v1/devices/discover":
                require(not body.keys() - {"host"})
                return await self.service.devices.discover(body.get("host"))
            if route == "/api/v1/pools/apply":
                require(not body.keys() - {"id", "reboot"})
                return await self.service.devices.apply_pools(body.get("id", ""), bool(body.get("reboot")))
            if route == "/api/v1/zigbee/permit-join":
                require(not body.keys() - {"seconds"})
                return await self.service.sensors.permit(body.get("seconds"))
            if route == "/api/v1/cloud/link":
                require(self.service.agent, "Agent cloud indisponible", 503)
                require(not body.keys() - {"url", "pairing_code", "name"})
                return await self.service.agent.link(body)
            match = re.fullmatch(r"/api/v1/devices/([^/]+)/presets", route)
            if match:
                return await self.service.devices.command(match[1], "create-preset", body)
        if method == "DELETE":
            match = re.fullmatch(r"/api/v1/devices/([^/]+)/presets/([a-z0-9][a-z0-9_-]{0,39})", route)
            if match:
                miner, preset = match.groups()
                heating = self.service.heating
                async with heating.lock:
                    profiles = heating.config["preset_profiles"].get(miner, [])
                    require(
                        not any(profile["id"] == preset for profile in profiles),
                        "Retirez ce preset des réglages du thermostat avant de le supprimer",
                        409,
                    )
                    return await self.service.devices.command(miner, "delete-preset", {"id": preset})
        if method == "DELETE" and route == "/api/v1/cloud/link":
            require(self.service.agent, "Agent cloud indisponible", 503)
            return await self.service.agent.unlink()
        raise APIError(404, "Route inconnue")

    def remove_sensor_assignments(self, identifiers):
        layout = self.service.installation.layout
        assignments = [
            a for a in layout["assignments"] if not (a["kind"] == "sensor" and a["id"] in identifiers)
        ]
        if len(assignments) != len(layout["assignments"]):
            self.service.installation.save(layout | {"assignments": assignments})

    async def source_route(self, method, route, body):
        manager = self.service.sensors
        prefix = "/api/v1/sensor-sources"
        if route == prefix and method == "GET":
            return manager.source_status()
        if route == prefix and method == "POST":
            return await manager.save_source(body)
        if route == prefix + "/test" and method == "POST":
            return await manager.probe({k: v for k, v in body.items() if k != "id"}, body.get("id"))
        if route == prefix + "/dedicated" and method == "PUT":
            require(not body.keys() - {"enabled", "mqtt"})
            return await manager.set_dedicated(body.get("enabled"), body.get("mqtt"))
        match = re.fullmatch(prefix + r"/([a-f0-9]{32})(?:/(candidates|discover|imports))?", route)
        if match:
            identifier, action = match.groups()
            if action == "candidates" and method == "GET":
                return manager.candidates_for(identifier)
            if action == "discover" and method == "POST":
                await manager.probe({}, identifier)
                return manager.candidates_for(identifier)
            if action == "imports" and method == "PUT":
                require(not body.keys() - {"ids", "room_id"})
                room = body.get("room_id", "")
                layout = self.service.installation.layout
                require(not room or any(r["id"] == room for r in layout["rooms"]), "Pièce inconnue")
                previous = {s["id"] for s in manager.list() if s.get("source_id") == identifier}
                selected = manager.import_sensors(identifier, body.get("ids"))
                self.remove_sensor_assignments(previous - {s["id"] for s in manager.list()})
                if room:
                    layout = self.service.installation.layout
                    assignments = [
                        a
                        for a in layout["assignments"]
                        if not (a["kind"] == "sensor" and a["id"] in selected)
                    ]
                    assignments += [{"id": item, "kind": "sensor", "room_id": room} for item in selected]
                    self.service.installation.save(layout | {"assignments": assignments})
                return {"ids": selected}
            if action is None and method == "PUT":
                return await manager.save_source(body, identifier)
            if action is None and method == "DELETE":
                previous = {s["id"] for s in manager.list() if s.get("source_id") == identifier}
                result = await manager.delete_source(identifier)
                self.remove_sensor_assignments(previous - {s["id"] for s in manager.list()})
                return result
        raise APIError(404, "Route de source inconnue")

    async def handle(self, request):
        if request.path.startswith("/api/v1/auth/"):
            return await self.auth(request)
        audit = context(request)
        if self.service.auth.authenticated(request.cookies.get(COOKIE, "")):
            audit["actor"] = "local_admin"

        try:
            if request.path == "/api/v1/cloud/link":
                require(same_origin(request.host, request.headers.get("Origin", "")), "Origine invalide", 403)
            if request.method not in {"GET", "HEAD", "OPTIONS"} and request.path.startswith(
                "/api/v1/updates"
            ):
                require(same_origin(request.host, request.headers.get("Origin", "")), "Origine invalide", 403)
                if request.path == "/api/v1/updates/install":
                    try:
                        local = ipaddress.ip_address(audit["client_ip"]).is_loopback
                    except ValueError:
                        local = False
                    require(
                        local, "Installation autorisée uniquement depuis la machine serveur (localhost)", 403
                    )
            raw = await request.read()
        except (APIError, web.HTTPException) as error:
            self.audit_command(request.method, request.path, {}, error.status, audit=audit)
            raise
        result = await self.dispatch(request.method, request.raw_path, raw, audit=audit)
        if request.path == "/api/v1/updates" and request.method == "GET":
            try:
                result["can_install"] = ipaddress.ip_address(audit["client_ip"]).is_loopback
            except ValueError:
                result["can_install"] = False
        return web.json_response(result)

    async def auth(self, request):
        auth = self.service.auth
        token = request.cookies.get(COOKIE, "")
        audit = context(request)
        if auth.authenticated(token):
            audit["actor"] = "local_admin"
        if request.method == "GET" and request.path == "/api/v1/auth/status":
            return web.json_response(auth.status(token))
        try:
            body = await request.json()
        except (ValueError, UnicodeError):
            self.audit_command(request.method, request.path, {}, 400, audit=audit)
            raise APIError(400, "JSON invalide") from None
        require(isinstance(body, dict), "JSON invalide")
        route = request.path
        try:
            if request.method == "POST" and route == "/api/v1/auth/setup":
                token = await auth.setup(body)
            elif request.method == "POST" and route == "/api/v1/auth/login":
                token = await auth.login(body.get("username"), body.get("password"))
            elif request.method == "POST" and route == "/api/v1/auth/logout":
                auth.logout(token)
                token = ""
            elif route == "/api/v1/auth/account" and request.method in {"POST", "PUT", "DELETE"}:
                token = await auth.account(request.method, body)
            else:
                raise APIError(404, "Route inconnue")
        except APIError as error:
            self.audit_command(request.method, route, {}, error.status, audit=audit)
            raise
        if auth.authenticated(token):
            audit["actor"] = "local_admin"
        self.audit_command(request.method, route, {}, 200, audit=audit)
        for event in self.service.sensors.subscribers:
            event.set()
        response = web.json_response(auth.status(token))
        if token:
            response.set_cookie(
                COOKIE,
                token,
                httponly=True,
                samesite="Strict",
                max_age=SESSION_SECONDS,
                secure=request.secure or request.headers.get("Origin", "").startswith("https://"),
                path="/",
            )
        else:
            response.del_cookie(COOKIE, path="/")
        return response

    async def events(self, request):
        require(len(self.service.sensors.subscribers) < 64, "Trop de flux", 503)
        event = asyncio.Event()
        self.service.sensors.subscribers.add(event)
        response = web.StreamResponse(
            headers={
                "Content-Type": "text/event-stream",
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            }
        )
        await response.prepare(request)
        try:
            await response.write(b"retry: 5000\n\n")
            while True:
                if self.service.auth.enabled and not self.service.auth.authenticated(
                    request.cookies.get(COOKIE, "")
                ):
                    break
                payload = json.dumps(
                    {"sensors": self.service.sensors.list(), "status": self.service.sensors.status()}
                )
                await response.write(("event: update\ndata: " + payload + "\n\n").encode())
                event.clear()
                try:
                    async with asyncio.timeout(30):
                        await event.wait()
                except TimeoutError:
                    pass
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            self.service.sensors.subscribers.discard(event)
        return response
