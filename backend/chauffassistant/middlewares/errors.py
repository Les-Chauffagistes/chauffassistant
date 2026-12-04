"""Shared HTTP error responses. Domain services do not depend on aiohttp."""

from aiohttp import web
from chauff_cmn.logging import logger as log

from chauffassistant.models.errors import APIError


@web.middleware
async def errors(request, handler):
    try:
        response = await handler(request)
    except APIError as error:
        response = web.json_response({"error": error.message}, status=error.status)
    except web.HTTPException as error:
        response = (
            web.Response(status=error.status, headers=error.headers, body=error.body)
            if 300 <= error.status < 400
            else web.json_response({"error": error.reason}, status=error.status)
        )
    except Exception:
        log.bind(path=request.path).exception("request failed")
        response = web.json_response({"error": "Service indisponible"}, status=503)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers.setdefault("Cache-Control", "no-store")
    return response
