from backend.plugins.base import SAMPLED_READING
from pathlib import Path
import tempfile
import time

from tests.api import MockApiTestCase


class PluginTests(MockApiTestCase):
    def test_cpu_temperature_can_trigger_on_a_reading_without_a_threshold(self):
        temperature = Path(self.enterContext(tempfile.TemporaryDirectory())) / "temperature"
        temperature.write_text("45000")
        source = self.request("POST", "/api/devices", {
            "kind": "cpu_temperature", "name": "CPU", "options": {"path": str(temperature)},
        })
        ident = source["id"]
        event = next(item for item in source["definition"]["events"] if item["name"] == SAMPLED_READING)
        self.assertEqual([field["name"] for field in event["payload"]], ["temperature_c"])
        captured = self.request("GET", f"/api/workflows/capture?device_id={ident}&event={SAMPLED_READING}")
        self.assertEqual(captured["payload"], {"temperature_c": 45})

        flow = self.workflow({"device_id": ident, "capability": SAMPLED_READING},
                             {"device_id": ident, "capability": "__record_reading", "inputs": {"port": "temperature_c"}})
        path = f"/api/workflows/{flow['id']}/runs"
        deadline = time.monotonic() + 5
        runs = self.request("GET", path)
        while not runs and time.monotonic() < deadline:
            time.sleep(.025)
            runs = self.request("GET", path)
        self.assertTrue(runs)
        self.assertEqual(runs[0]["steps"]["trigger"]["output"]["payload"], {"temperature_c": 45})
