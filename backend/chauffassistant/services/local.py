"""Local aiohttp application and background regulation lifecycle."""

import asyncio
from pathlib import Path

from chauff_cmn.logging import logger as log

from chauffassistant.repositories.installation import Installation
from chauffassistant.services.devices import Devices
from chauffassistant.services.local_auth import LocalAuth
from chauffassistant.services.sensor_sources import SensorManager
from chauffassistant.services.updates import Updates
from chauffassistant.settings import Settings


class Local:
    def __init__(self, state_dir=None, *, version=None, revision=None, zigbee_dir=None, settings=None):
        config = settings or Settings()
        overrides = {}
        if state_dir is not None:
            overrides["state_dir"] = Path(state_dir)
        if zigbee_dir is not None:
            overrides["zigbee_data_dir"] = Path(zigbee_dir)
        self.settings = config.model_copy(update=overrides)
        self.state_dir = self.settings.state_dir
        self.version = self.settings.version if version is None else version
        self.revision = self.settings.revision if revision is None else revision
        self.auth = LocalAuth(self.state_dir)
        self.updates = Updates(self.settings, self.version)
        self.devices = Devices(self.state_dir, settings=self.settings)
        self.installation = Installation(self.state_dir / "installation")
        self.sensors = SensorManager(
            self.settings.zigbee_directory, self.settings.stale_seconds, settings=self.settings
        )
        self.heating, self.agent, self.client, self.weather = None, None, None, None

    async def regulate(self):
        while True:
            try:
                await self.heating.tick()
            except Exception:
                log.exception("regulation cycle failed")
            await asyncio.sleep(30)

    async def collect(self):
        while True:
            try:
                miners = await self.devices.list()
                records = [{"id": m["id"], "kind": "miner", "name": m["name"], "data": m} for m in miners]
                records += [
                    {"id": s["id"], "kind": "sensor", "name": s["name"], "data": s}
                    for s in self.sensors.list()
                ]
                if records:
                    self.installation.append(records)
            except Exception:
                log.exception("history collection failed")
            await asyncio.sleep(60)

    async def discover_on_start(self):
        while True:
            try:
                if await self.devices.discover():
                    return
            except Exception:
                log.warning("startup discovery unavailable; retrying")
            await asyncio.sleep(30)
