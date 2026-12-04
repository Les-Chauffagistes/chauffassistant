"""Authorize every local HTTP route, including SSE, before equipment access."""

from aiohttp import web

from chauffassistant.models.errors import APIError, require
from chauffassistant.services.local_auth import COOKIE
from chauffassistant.v1.handlers.audit import context
from chauffassistant.v1.handlers.origin import same_origin


def authentication(auth, audit):
    @web.middleware
    async def middleware(request, handler):
        public = request.path in {
            "/api/v1/health",
            "/api/v1/auth/status",
            "/api/v1/auth/setup",
            "/api/v1/auth/login",
            "/api/v1/auth/logout",
        }
        try:
            if not public:
                require(auth.configured, "Configurez le premier démarrage", 403)
                require(
                    not auth.enabled or auth.authenticated(request.cookies.get(COOKIE, "")),
                    "Connexion requise",
                    401,
                )
            if request.method not in {"GET", "HEAD", "OPTIONS"} and (
                auth.enabled or request.path.startswith("/api/v1/auth/")
            ):
                origin = request.headers.get("Origin")
                require(not origin or same_origin(request.host, origin), "Origine invalide", 403)
                require(request.content_type == "application/json", "Une requête JSON est nécessaire", 415)
        except APIError as error:
            audit(request.method, request.path, {}, error.status, audit=context(request))
            raise
        return await handler(request)

    return middleware
