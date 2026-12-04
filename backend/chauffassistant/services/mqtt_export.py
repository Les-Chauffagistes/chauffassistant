"""Publish dedicated Zigbee readings without accepting MQTT commands."""

import asyncio
import json
from uuid import uuid4

from chauff_cmn.logging import logger as log
from paho.mqtt import client as mqtt


def snapshot(sensors):
    records = {}
    inventory = []
    for sensor in sensors.list():
        if sensor.get("source_id") != "dedicated":
            continue
        ieee = sensor["id"].removeprefix("zigbee-")
        fields = ("temperature", "humidity", "battery", "power", "energy", "voltage", "current")
        readings = {key: sensor[key] for key in fields if sensor.get(key) is not None}
        # Never turn a retained observation into a fresh measurement.
        if sensor.get("last_seen"):
            records[ieee] = readings | {"last_seen": sensor["last_seen"]}
        records[f"{ieee}/availability"] = {"state": "online" if sensor["online"] else "offline"}
        inventory.append({
            "ieee_address": ieee,
            "friendly_name": ieee,
            "type": "EndDevice",
            "definition": {
                "description": sensor["name"],
                "vendor": sensor.get("manufacturer") or "ChauffAssistant",
                "model": sensor.get("model", ""),
                "exposes": [{"property": key} for key in
                            (("temperature", "humidity", "battery") if sensor["type"] == "temperature_sensor"
                             else ("power", "energy", "voltage", "current"))],
            },
        })
    return records | {"bridge/devices": inventory,
                      "bridge/state": {"state": "online" if sensors.connected else "offline"}}


async def publish_sensors(sensors, settings):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"chauffassistant-{uuid4().hex}")
    root = settings.mqtt_export_topic.rstrip("/")
    if settings.mqtt_export_username:
        client.username_pw_set(settings.mqtt_export_username, settings.mqtt_export_password.get_secret_value())
    if settings.mqtt_export_tls:
        client.tls_set()
    client.will_set(f"{root}/bridge/state", '{"state":"offline"}', qos=1, retain=True)
    client.reconnect_delay_set(min_delay=2, max_delay=30)
    client.max_queued_messages_set(512)
    client.connect_async(settings.mqtt_export_host, settings.mqtt_export_port, keepalive=20)
    client.loop_start()
    previous = set()
    try:
        while True:
            if client.is_connected():
                data = snapshot(sensors)
                for topic in sorted(previous - data.keys()):
                    client.publish(f"{root}/{topic}", "", qos=1, retain=True)
                for topic, value in data.items():
                    client.publish(f"{root}/{topic}", json.dumps(value, ensure_ascii=False), qos=1, retain=True)
                previous = set(data)
            await asyncio.sleep(5)
    finally:
        if client.is_connected():
            info = client.publish(f"{root}/bridge/state", '{"state":"offline"}', qos=1, retain=True)
            try:
                await asyncio.to_thread(info.wait_for_publish, 2)
            except (RuntimeError, ValueError):
                log.warning("MQTT sensor export could not announce shutdown")
        client.disconnect()
        await asyncio.to_thread(client.loop_stop)
