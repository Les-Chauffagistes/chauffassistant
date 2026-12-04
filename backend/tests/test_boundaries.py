import asyncio
import json
import sys

from chauff_cmn.logging import configure, logger
from chauffassistant.services.sensors import Sensors
from chauffassistant.settings import Settings


def test_logs_use_shared_json_contract_without_config_secrets(capsys):
    configure(service="chauffassistant-local", level="INFO")
    logger.bind(component="heating").info("cycle completed")
    payload = json.loads(capsys.readouterr().out)
    assert payload["service"] == "chauffassistant-local" and payload["level"] == "INFO"
    assert payload["component"] == "heating" and payload["message"] == "cycle completed"
    assert "timestamp" in payload and "trace_id" in payload


async def test_zigbee_driver_correlates_replies_without_a_usb_device(tmp_path):
    script = tmp_path / "bridge.py"
    script.write_text(
        'import json,sys\nprint(json.dumps({"type":"status","state":"online"}),flush=True)\nfor line in sys.stdin:\n command=json.loads(line)\n print(json.dumps({"type":"reply","id":command["id"],"ok":True}),flush=True)\n'
    )
    settings = Settings(
        _env_file=None, zigbee_node=sys.executable, zigbee_script=script, zigbee_serial_port="/dev/ttyUSB0"
    )
    sensors = Sensors(tmp_path / "zigbee", settings=settings)
    task = asyncio.create_task(sensors.run())
    try:
        async with asyncio.timeout(3):
            while not sensors.connected:
                await asyncio.sleep(0.01)
            assert await sensors.permit(0) == {"ok": True}
            assert sensors.bridge.requests == {}
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    assert sensors.bridge.process.returncode is not None
