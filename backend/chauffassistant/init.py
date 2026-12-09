"""Application composition: HTTP handlers, services, adapters and background lifecycle."""

import asyncio

from aiohttp import ClientSession, ClientTimeout, web
from chauff_cmn.logging import configure
from chauff_cmn.logging import logger as log

from chauffassistant.drivers.weather import Weather
from chauffassistant.middlewares.errors import errors
from chauffassistant.middlewares.local_auth import authentication
from chauffassistant.services.agent import Agent
from chauffassistant.services.heating import Heating
from chauffassistant.services.local import Local
from chauffassistant.services.mqtt_export import publish_sensors
from chauffassistant.settings import Settings
from chauffassistant.v1.handlers.local import LocalHandlers


def create_local_app(service=None, *, settings=None, background=True):
    service = service or Local(settings=settings or Settings())
    handlers = LocalHandlers(service)
    app = web.Application(
        middlewares=[errors, authentication(service.auth, handlers.audit_command)],
        client_max_size=1024 * 1024,
    )
    app.router.add_get("/api/v1/sensors/events", handlers.events)
    app.router.add_route("*", "/{tail:.*}", handlers.handle)

    async def lifecycle(app):
        tasks = []
        async with (
            ClientSession(timeout=ClientTimeout(total=15)) as session,
            ClientSession(timeout=ClientTimeout(total=1800, sock_read=60)) as update_session,
        ):
            service.client = session
            service.updates.client = update_session
            service.weather = Weather(session, api_key=service.settings.open_meteo_api_key.get_secret_value())
            service.heating = Heating(
                service.state_dir / "installation",
                service.installation,
                service.devices,
                service.sensors,
                service.weather,
                sensor_timeout=service.settings.stale_seconds,
            )
            service.devices.guard = service.heating.guard
            try:
                service.agent = Agent(service.state_dir / "cloud", handlers.dispatch, session)
            except (OSError, ValueError):
                log.exception("cloud agent unavailable; local heating remains active")
            if background:
                tasks = [
                    asyncio.create_task(coro)
                    for coro in (
                        service.sensors.run(),
                        service.regulate(),
                        service.collect(),
                        service.discover_on_start(),
                    )
                ]
                if service.settings.mqtt_export_host:
                    tasks.append(asyncio.create_task(publish_sensors(service.sensors, service.settings)))
                if service.agent:
                    tasks.append(asyncio.create_task(service.agent.run()))
            try:
                yield
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                await service.devices.close()

    app.cleanup_ctx.append(lifecycle)
    return app


def create_app(mode, settings):
    if mode != "local":
        raise ValueError("Le cloud est dans Les-Chauffagistes/chauffassistant-cloud")
    configure(service="chauffassistant-local", level=settings.log_level)
    return create_local_app(settings=settings)
