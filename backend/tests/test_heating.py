import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from chauffassistant.drivers.miners import Braiins
from chauffassistant.models.errors import APIError
from chauffassistant.models.protocol import stamp
from chauffassistant.repositories.installation import Installation
from chauffassistant.services.devices import Devices
from chauffassistant.services.heating import Heating, Regulator, defaults, scheduled_target, validate


def sample():
    layout = {
        "houses": [{"id": "home", "name": "Maison"}],
        "rooms": [{"id": "living", "name": "Salon", "house_id": "home"}],
        "assignments": [
            {"id": "s1", "kind": "sensor", "room_id": "living"},
            {"id": "m1", "kind": "miner", "room_id": "living"},
        ],
    }
    config = defaults() | {
        "enabled": True,
        "mode": "control",
        "buildings": {"home": {"kind": "house", "insulation": "average", "weather": False}},
        "rooms": {
            "living": {
                "area": 20,
                "height": 2.5,
                "inertia": 12,
                "other_heating": "none",
                "other_known": True,
                "other_watts": 0,
            }
        },
        "zones": [
            {
                "id": "z1",
                "name": "Salon",
                "house_id": "home",
                "room_ids": ["living"],
                "master_id": "s1",
                "enabled": True,
                "target": None,
                "schedule": [],
            }
        ],
    }
    return layout, config


@pytest.mark.parametrize("hour,target", [(20, 20), (21, 18), (22, 18), (4, 18), (5, 20), (12, 20)])
def test_overnight_schedule_uses_paris_timezone(hour, target):
    config = defaults() | {"schedule": [{"start": "22:00", "end": "06:00", "target": 18}]}
    at = datetime(2026, 11, 11, hour, 0, tzinfo=timezone.utc)
    assert scheduled_target(config, {"target": None, "schedule": []}, at) == target


def test_local_target_and_schedule_priority():
    config = defaults() | {"schedule": [{"start": "22:00", "end": "06:00", "target": 18}]}
    at = datetime(2026, 11, 11, 23, tzinfo=timezone.utc)
    assert scheduled_target(config, {"target": 21}, at) == 21
    assert (
        scheduled_target(
            config, {"target": 21, "schedule": [{"start": "23:00", "end": "02:00", "target": 17}]}, at
        )
        == 17
    )


def test_overlap_after_midnight_is_rejected():
    layout, config = sample()
    config["schedule"] = [
        {"start": "22:00", "end": "06:00", "target": 18},
        {"start": "05:00", "end": "08:00", "target": 21},
    ]
    with pytest.raises(APIError, match="chevaucher"):
        validate(config, layout)


@pytest.mark.parametrize(
    "patch", [{"target": float("nan")}, {"target": 29}, {"timezone": "invalid"}, {"interval_seconds": 5}]
)
def test_unsafe_config_rejected(patch):
    layout, config = sample()
    with pytest.raises(APIError):
        validate(config | patch, layout)


def test_quantized_temperature_does_not_duplicate_trend_samples():
    regulator = Regulator()
    config = defaults()
    at = datetime(2026, 11, 11, 12, tzinfo=timezone.utc)
    for i in range(6):
        result = regulator.update(at + timedelta(minutes=i), at, 19, 20, 0.3, 600, 36, 0, 10, config)
    assert len(regulator.samples) == 1 and result["trend_c_per_hour"] == 0
    assert result["demand_watts"] > 0
    result = regulator.update(
        at + timedelta(minutes=7), at + timedelta(minutes=7), 21, 20, 0.3, 600, 36, 0, 10, config
    )
    assert result["demand_watts"] == 0


class Miners:
    def __init__(self):
        self.commands = []

    async def list(self):
        return [
            {
                "id": "m1",
                "name": "Mineur",
                "online": True,
                "status": {
                    "power_watts": 300,
                    "power_available": True,
                    "power_estimated": True,
                    "hashrate_ths": 3,
                    "hashrate_available": True,
                    "can_start": True,
                },
                "capabilities": {
                    "set_power_target": True,
                    "start_stop": True,
                    "min_power_watts": 200,
                    "max_power_watts": 1000,
                },
            }
        ]

    async def command(self, identifier, action, body, automated=False):
        self.commands.append((identifier, action, body, automated))


class Probes:
    def __init__(self, temperature=19, stale=False):
        self.temperature, self.stale = temperature, stale

    def list(self, at):
        return [
            {
                "id": "s1",
                "temperature": self.temperature,
                "last_seen": stamp(at - timedelta(hours=1) if self.stale else at),
                "state": "stale" if self.stale else "online",
            }
        ]


class Weather:
    async def fetch(self, *args):
        return {"temperature": None, "source": "Sans météo"}


@pytest.mark.parametrize("temperature,stale", [(19, True), (30, False)])
async def test_stale_or_overheated_master_stops_miner(tmp_path, temperature, stale):
    layout, config = sample()
    installation = Installation(tmp_path)
    installation.save(layout)
    miners = Miners()
    engine = Heating(tmp_path, installation, miners, Probes(temperature, stale), Weather())
    engine.config = config
    await engine.tick()
    assert engine.states[0]["state"] == "safe"
    assert miners.commands == [("m1", "mining", {"mode": "stop"}, True)]


async def test_extended_sensor_timeout_holds_power_then_stops(tmp_path):
    layout, config = sample()
    installation = Installation(tmp_path)
    installation.save(layout)
    miners = Miners()
    probes = Probes()
    base = datetime.now(timezone.utc)
    probes.list = lambda at: [{
        "id": "s1",
        "temperature": 19,
        "last_seen": stamp(base),
        "state": "online",
    }]
    engine = Heating(tmp_path, installation, miners, probes, Weather(), sensor_timeout=3600)
    engine.config = config

    await engine.tick(base + timedelta(minutes=59))
    assert engine.states[0]["state"] == "waiting_sensor"
    assert engine.states[0]["sensor_last_seen"] == stamp(base)
    assert engine.states[0]["sensor_timeout_seconds"] == 3600
    assert engine.states[0]["demand_watts"] is None
    assert "reason" not in engine.states[0]["decisions"][0]
    assert engine.states[0]["decisions"][0]["status"] == "waiting"
    assert not miners.commands

    await engine.tick(base + timedelta(hours=1))
    assert engine.states[0]["state"] == "safe"
    assert miners.commands == [("m1", "mining", {"mode": "stop"}, True)]


async def test_observe_never_sends_commands(tmp_path):
    layout, config = sample()
    installation = Installation(tmp_path)
    installation.save(layout)
    miners = Miners()
    engine = Heating(tmp_path, installation, miners, Probes(), Weather())
    engine.config = config | {"mode": "observe"}
    await engine.tick()
    assert engine.states[0]["state"] == "observe" and not miners.commands


async def test_manual_stop_disables_zone_and_survives_restart(tmp_path):
    layout, config = sample()
    installation = Installation(tmp_path)
    installation.save(layout)
    miners = Miners()
    engine = Heating(tmp_path, installation, miners, Probes(), Weather())
    engine.config = config
    with pytest.raises(APIError):
        await engine.guard("m1", "power-target", "")
    await engine.guard("m1", "mining", "stop")
    assert not engine.config["zones"][0]["enabled"]
    assert not Heating(tmp_path, installation, miners, Probes(), Weather()).config["zones"][0]["enabled"]


async def test_thermostat_allows_editing_presets_without_releasing_control(tmp_path):
    layout, config = sample()
    installation = Installation(tmp_path)
    installation.save(layout)
    devices = Devices(tmp_path)
    engine = Heating(tmp_path, installation, devices, Probes(), Weather())
    engine.config = config
    devices.guard = engine.guard
    driver = Braiins("127.0.0.1", "S9", "22.08.1-plus")
    driver.create_preset = AsyncMock()
    driver.save_editor = AsyncMock()
    devices.auto_connect = AsyncMock()
    devices.entries["m1"] = {"driver": driver, "lock": asyncio.Lock()}

    await devices.command("m1", "create-preset", {"id": "eco"})
    await devices.command("m1", "preset-editor", {"id": "normal", "revision": ""})
    driver.create_preset.assert_awaited_once_with("eco", None)
    driver.save_editor.assert_awaited_once_with({"id": "normal", "revision": ""})
    await devices.command("m1", "preset-editor", {"id": "normal", "revision": "existing"})
    driver.save_editor.assert_awaited_with({"id": "normal", "revision": "existing"})
    with pytest.raises(APIError):
        await devices.command("m1", "preset", {"id": "eco"})
    assert engine.owner("m1") is not None


async def test_calibrated_nano_does_not_reapply_unchanged_level(tmp_path):
    layout, config = sample()
    installation = Installation(tmp_path)
    installation.save(layout)
    miners = Miners()
    engine = Heating(tmp_path, installation, miners, Probes(), Weather())
    engine.config = config | {
        "preset_profiles": {
            "nano": [
                {"id": "low", "watts": 100},
                {"id": "medium", "watts": 200},
                {"id": "high", "watts": 300},
            ]
        }
    }
    miner = {
        "id": "nano",
        "name": "Nano",
        "online": True,
        "status": {"heat_mode": "low", "performance_mode": "preset"},
        "capabilities": {"set_heat_mode": True},
    }
    decision = await engine.apply(miner, 90, datetime.now(timezone.utc), False, True)
    assert decision["status"] == "unchanged" and not miners.commands
    miner["status"]["heat_mode"] = "medium"
    decision = await engine.apply(miner, 0, datetime.now(timezone.utc), True, True)
    assert decision["preset"] == "low" and decision["watts"] == 100
    assert miners.commands == [("nano", "heat-mode", {"mode": "low"}, True)]


    at = datetime.now(timezone.utc)
    engine.last.clear()
    miners.commands.clear()
    miner["status"]["heat_mode"] = "low"
    await engine.apply(miner, 300, at, False, True)
    miner["status"]["heat_mode"] = "high"
    decision = await engine.apply(miner, 100, at, False, True)
    assert decision["status"] == "waiting"
    later = at + timedelta(minutes=10)
    await engine.apply(miner, 100, later, False, True)
    assert miners.commands == [
        ("nano", "heat-mode", {"mode": "high"}, True),
        ("nano", "heat-mode", {"mode": "low"}, True),
    ]

async def test_tuner_power_ramps_by_ten_percent_and_avoids_small_rewrites(tmp_path):
    layout, config = sample()
    installation = Installation(tmp_path)
    installation.save(layout)
    miners = Miners()
    engine = Heating(tmp_path, installation, miners, Probes(), Weather())
    engine.config = config
    miner = (await miners.list())[0]
    miner["status"]["target_power"] = 300
    decision = await engine.apply(miner, 900, datetime.now(timezone.utc), False, True)
    assert decision["watts"] == 400
    assert miners.commands == [("m1", "power-target", {"watts": 400}, True)]
    engine.last.clear()
    miners.commands.clear()
    miner["status"]["target_power"] = 390
    decision = await engine.apply(miner, 400, datetime.now(timezone.utc), False, True)
    assert decision["status"] == "unchanged" and not miners.commands
