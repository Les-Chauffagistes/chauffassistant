"""Lifecycle and read-only access for the optional embedded sensor broker."""

import asyncio
import json
from dataclasses import dataclass
from hmac import compare_digest

from amqtt.broker import Broker
from amqtt.contexts import Action
from amqtt.plugins.base import BaseAuthPlugin, BaseTopicPlugin

from chauffassistant.services.mqtt_export import snapshot

TOPIC = "chauffassistant/zigbee"
USERNAME = "capteurs"


class SensorReaderAuth(BaseAuthPlugin):
    @dataclass
    class Config:
        password: str

    async def authenticate(self, *, session):
        # A Last Will is also a publication. Refuse it and persistent sessions.
        return (
            session.username == USERNAME
            and session.clean_session
            and not session.will_flag
            and isinstance(session.password, str)
            and compare_digest(session.password.encode(), self.config.password.encode())
        )


class SensorReaderTopics(BaseTopicPlugin):
    async def topic_filtering(self, *, session=None, topic=None, action=None):
        if action == Action.SUBSCRIBE:
            return topic == f"{TOPIC}/#"
        return action == Action.RECEIVE and bool(topic and topic.startswith(f"{TOPIC}/"))


class SensorBroker:
    def __init__(self, sensors, config):
        self.sensors = sensors
        self.broker = Broker({
            "listeners": {"default": {
                "type": "tcp", "bind": f"0.0.0.0:{config['port']}", "max_connections": 16,
            }},
            "plugins": {
                f"{__name__}.SensorReaderAuth": {"password": config["password"]},
                f"{__name__}.SensorReaderTopics": {},
            },
        })
        self.task = None

    async def start(self):
        await self.broker.start()
        self.task = asyncio.create_task(self.publish())

    async def publish(self):
        previous = {}
        while True:
            current = {
                f"{TOPIC}/{topic}": json.dumps(value, ensure_ascii=False).encode()
                for topic, value in snapshot(self.sensors).items()
            }
            for topic in previous.keys() | current.keys():
                payload = current.get(topic, b"")
                if payload == previous.get(topic):
                    continue
                await self.broker.retain_message(None, topic, payload, qos=0)
                await self.broker.internal_message_broadcast(topic, payload, qos=0)
            previous = current
            await asyncio.sleep(2)

    async def close(self):
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            await self.broker.shutdown()
            self.task = None
