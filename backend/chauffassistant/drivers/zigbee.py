"""Supervise the Node USB bridge and correlate its replies; no heating policy here."""

import asyncio
import json
import secrets

from chauffassistant.models.errors import require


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
        require(
            self.process and self.process.stdin and self.process.returncode is None,
            "Module Zigbee indisponible",
            503,
        )
        identifier = secrets.token_hex(8)
        future = asyncio.get_running_loop().create_future()
        self.requests[identifier] = future
        try:
            async with self.write_lock:
                self.process.stdin.write((json.dumps(command | {"id": identifier}) + "\n").encode())
                await self.process.stdin.drain()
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
                    async for line in self.process.stdout:
                        try:
                            self.frame(json.loads(line))
                        except (ValueError, TypeError):
                            continue
                    await self.process.wait()
                except Exception as problem:
                    error = str(problem)
                finally:
                    self.on_stopped(error)
                await asyncio.sleep(15)
        finally:
            if self.process and self.process.returncode is None:
                self.process.terminate()
                try:
                    async with asyncio.timeout(6):
                        await self.process.wait()
                except TimeoutError:
                    self.process.kill()
                    await self.process.wait()
