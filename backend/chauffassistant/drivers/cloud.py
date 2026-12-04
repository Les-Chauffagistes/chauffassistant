"""Bounded HTTPS client for the outbound on-premise relay."""

import json

from aiohttp import ClientTimeout

from chauffassistant.models.errors import require
from chauffassistant.models.protocol import MAX_RESPONSE


class CloudGateway:
    def __init__(self, client):
        self.client = client

    async def post(self, config, path, body=None):
        headers = {"Authorization": "Bearer " + config["token"]} if config.get("token") else {}
        async with self.client.post(
            config["url"] + path,
            json=body,
            headers=headers,
            allow_redirects=False,
            timeout=ClientTimeout(total=60),
        ) as response:
            require(200 <= response.status < 300, f"Cloud HTTP {response.status}", 502)
            if response.status == 204:
                return None
            raw = await response.content.read(3 * MAX_RESPONSE + 1)
            require(len(raw) <= 3 * MAX_RESPONSE, "Réponse cloud trop volumineuse", 502)
            return json.loads(raw)
