"""Open-Meteo adapter with bounded responses and expiring observations."""

import json
from datetime import datetime, timezone

from aiohttp import ClientTimeout

from chauffassistant.models.errors import require
from chauffassistant.models.protocol import instant, stamp
from chauffassistant.models.validation import finite


class Weather:
    def __init__(self, client, *, api_key=""):
        self.api_key = api_key
        self.client, self.cache = client, {}

    async def get(self, endpoint, params):
        if key := self.api_key:
            endpoint = endpoint.replace("https://api.", "https://customer-api.").replace(
                "https://geocoding-api.", "https://customer-geocoding-api."
            )
            params["apikey"] = key
        async with self.client.get(
            endpoint, params=params, timeout=ClientTimeout(total=8), allow_redirects=False
        ) as response:
            require(response.status == 200, "Service météo indisponible", 503)
            raw = await response.content.read(128 * 1024 + 1)
            require(len(raw) <= 128 * 1024, "Réponse météo trop volumineuse", 503)
            return json.loads(raw)

    async def fetch(self, identifier, building, at):
        if not building.get("weather"):
            return {"temperature": None, "source": "Sans météo", "error": "Correction intérieure uniquement"}
        key = json.dumps(building, sort_keys=True)
        cache = self.cache.get(identifier)
        if not cache or cache["key"] != key or (at - cache["fetched"]).total_seconds() > 1800:
            try:
                data = await self.get(
                    "https://api.open-meteo.com/v1/forecast",
                    {
                        "latitude": building["latitude"],
                        "longitude": building["longitude"],
                        "current": "temperature_2m",
                        "timeformat": "unixtime",
                    },
                )
                current = data["current"]
                observed = datetime.fromtimestamp(current["time"], timezone.utc)
                require(
                    finite(current["temperature_2m"])
                    and -60 <= current["temperature_2m"] <= 60
                    and -600 <= (at - observed).total_seconds() <= 7200,
                    "Météo périmée",
                    503,
                )
                cache = {
                    "key": key,
                    "fetched": at,
                    "weather": {
                        "temperature": current["temperature_2m"],
                        "time": stamp(observed),
                        "source": "Open-Meteo",
                    },
                }
            except Exception:
                previous = (
                    cache["weather"]
                    if cache and cache["key"] == key
                    else {"temperature": None, "source": "Open-Meteo"}
                )
                cache = {"key": key, "fetched": at, "weather": {**previous, "error": "Météo indisponible"}}
            self.cache[identifier] = cache
        result = dict(cache["weather"])
        if result.get("time") and (at - instant(result["time"])).total_seconds() > 7200:
            result.update(temperature=None, error="Météo périmée")
        return result

    async def locations(self, name):
        require(2 <= len(name) <= 100, "Saisissez une localité de 2 à 100 caractères")
        data = await self.get(
            "https://geocoding-api.open-meteo.com/v1/search", {"name": name, "count": 5, "language": "fr"}
        )
        return [
            {k: place.get(k) for k in ("name", "latitude", "longitude", "country", "admin1")}
            for place in data.get("results", [])
        ]
