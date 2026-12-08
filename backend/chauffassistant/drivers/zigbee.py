"""Supervise the Node USB bridge and correlate its replies; no heating policy here."""

import asyncio
import json
import logging
import secrets

from chauffassistant.models.errors import require

logger = logging.getLogger(__name__)


class ZigbeeBridge:
    def __init__(self, settings, directory, resolve, on_frame, on_started, on_stopped):
        self.settings, self.directory, self.resolve = settings, directory, resolve
        self.on_frame, self.on_started, self.on_stopped = on_frame, on_started, on_stopped
        self.process = None
        self.requests = {}
        self.write_lock = asyncio.Lock()

    async def restart(self):
        if self.process and self.process.returncode is None:
            self.process.terminate()

    async def command(self, command):
        process = self.process
        require(
            process and process.stdin and process.returncode is None,
            "Module Zigbee indisponible",
            503,
        )
        identifier = secrets.token_hex(8)
        future = asyncio.get_running_loop().create_future()
        self.requests[identifier] = future
        try:
            async with self.write_lock:
                require(process is self.process, "Connexion Zigbee interrompue.", 503)
                process.stdin.write((json.dumps(command | {"id": identifier}) + "\n").encode())
                await process.stdin.drain()
            async with asyncio.timeout(15):
                result = await future
            require(result.get("ok"), result.get("error") or "Commande Zigbee refusée")
        finally:
            self.requests.pop(identifier, None)

    def frame(self, event):
        if event.get("type") == "reply":
            future = self.requests.get(event.get("id"))
            if future and not future.done():
                future.set_result(event)
        else:
            self.on_frame(event)

    async def read_frames(self):
        reader = self.process.stdout
        loop = asyncio.get_running_loop()
        deadline = loop.time() + 120
        ready = False
        heartbeat = False
        error = ""
        while True:
            try:
                async with asyncio.timeout_at(deadline):
                    line = await reader.readline()
            except TimeoutError:
                return "Le pont Zigbee ne répond plus." if ready else "Démarrage du pont Zigbee expiré."
            if not line:
                return error
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            kind = event.get("type")
            if kind == "heartbeat" and ready and heartbeat:
                deadline = loop.time() + 45
            elif kind == "status":
                state = event.get("state")
                if state == "online":
                    ready = True
                    heartbeat = event.get("heartbeat") is True
                    deadline = loop.time() + 45 if heartbeat else None
                    logger.info("Coordinateur Zigbee connecté")
                elif state == "offline":
                    error = event.get("error") or ""
                    deadline = loop.time() + 8
                self.frame(event)
            elif kind != "heartbeat":
                self.frame(event)

    async def stop_process(self):
        process = self.process
        if process and process.returncode is None:
            try:
                process.terminate()
                async with asyncio.timeout(6):
                    await process.communicate()
            except TimeoutError:
                if process.returncode is None:
                    process.kill()
                await process.communicate()
            except ProcessLookupError:
                await process.wait()

    async def run(self):
        try:
            while True:
                error = ""
                try:
                    config = self.resolve()
                    self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
                    self.process = await asyncio.create_subprocess_exec(
                        self.settings.zigbee_node,
                        str(self.settings.zigbee_script),
                        env=self.settings.bridge_environment(config, self.directory),
                        stdin=asyncio.subprocess.PIPE,
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.DEVNULL,
                        limit=1024 * 1024,
                    )
                    self.on_started(config)
                    error = await self.read_frames()
                    if not error and self.process.returncode not in (None, 0, -15):
                        error = f"Le pont Zigbee s’est arrêté (code {self.process.returncode})."
                except Exception as problem:
                    error = str(problem)
                finally:
                    await self.stop_process()
                    for future in self.requests.values():
                        if not future.done():
                            future.set_result({"ok": False, "error": "Connexion Zigbee interrompue."})
                    self.on_stopped(error)
                if error:
                    logger.warning("Pont Zigbee interrompu, nouvel essai dans 15 s : %s", error)
                await asyncio.sleep(15)
        finally:
            await self.stop_process()
