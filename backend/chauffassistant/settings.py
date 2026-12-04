"""Validated process configuration. Environment reads are confined to this module."""

import ipaddress
import json
import os
import re
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True, frozen=True)

    http_addr: str = ":8080"
    version: str = "dev"
    revision: str = "unknown"
    update_base_url: str = ""
    update_public_key: str = ""
    update_platform: Literal["", "windows-x64", "linux-x64", "macos-arm64", "macos-x64"] = ""
    update_channel: Literal["stable", "preview"] = "stable"
    update_managed: bool = False
    log_level: Literal["TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    state_dir: Path = Field(default_factory=lambda: Path.home() / ".config/chauffassistant/state")
    zigbee_data_dir: Path | None = None
    sensor_stale_after: str = "15m"
    discovery_cidr: str | None = None
    zigbee_serial_port: str = ""
    zigbee_adapter: Literal["ember", "zstack", "deconz"] = "ember"
    zigbee_baud_rate: Literal[38400, 57600, 115200, 230400, 460800] = 115200
    zigbee_channel: int = Field(default=20, ge=11, le=26)
    zigbee_rtscts: bool = False
    zigbee_node: str = "node"
    zigbee_script: Path = Path("zigbee/bridge.mjs")
    mqtt_export_host: str = ""
    mqtt_export_port: int = Field(default=1883, ge=1, le=65535)
    mqtt_export_topic: str = Field(default="chauffassistant/zigbee", pattern=r"^[^+\x00#\r\n]+$")
    mqtt_export_tls: bool = False
    mqtt_export_username: str = ""
    mqtt_export_password: SecretStr = SecretStr("")
    ssh_known_hosts: Path = Field(default_factory=lambda: Path.home() / ".config/chauffassistant/known_hosts")
    open_meteo_api_key: SecretStr = SecretStr("")

    @field_validator("http_addr")
    @classmethod
    def valid_address(cls, value):
        host, separator, port = value.rpartition(":")
        if not separator or not port.isdigit() or not 1 <= int(port) <= 65535:
            raise ValueError("HTTP_ADDR doit contenir un hôte optionnel et un port entre 1 et 65535")
        if host.startswith("[") != host.endswith("]"):
            raise ValueError("Adresse IPv6 invalide")
        return value

    @field_validator("sensor_stale_after")
    @classmethod
    def valid_duration(cls, value):
        if not re.fullmatch(r"[1-9][0-9]*(s|m|h)", value):
            raise ValueError("SENSOR_STALE_AFTER : durée positive en s, m ou h requise")
        return value

    @field_validator("discovery_cidr")
    @classmethod
    def valid_network(cls, value):
        if not value:
            return None
        network = ipaddress.ip_network(value, strict=False)
        if network.version != 4 or not network.is_private or not 22 <= network.prefixlen <= 30:
            raise ValueError("DISCOVERY_CIDR : réseau IPv4 privé /22 à /30 requis")
        return str(network)

    @property
    def host(self):
        return self.http_addr.rpartition(":")[0].strip("[]") or "0.0.0.0"

    @property
    def port(self):
        return int(self.http_addr.rpartition(":")[2])

    @property
    def stale_seconds(self):
        return int(self.sensor_stale_after[:-1]) * {"s": 1, "m": 60, "h": 3600}[self.sensor_stale_after[-1]]

    @property
    def zigbee_directory(self):
        return self.zigbee_data_dir or self.state_dir.parent / "zigbee"

    def bridge_environment(self, config, directory):
        return dict(
            os.environ,
            ZIGBEE_SERIAL_PORT=config["port"],
            ZIGBEE_DATA_DIR=str(directory),
            ZIGBEE_CONFIG=json.dumps(config),
        )
