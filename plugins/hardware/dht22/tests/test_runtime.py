import time
from unittest.mock import patch

from backend.runtime import service as main
from tests.api import MockApiTestCase


class PluginRuntimeTests(MockApiTestCase):
    def test_hardware_samples_without_a_workflow_and_shares_reads_with_thresholds(self):
        led = self.request("POST", "/api/devices", {"kind": "led", "name": "Alert", "pin": 18})
        action = {"device_id": led["id"], "capability": "on"}
        reads = []
        run_device_action = main.run_device_action

        async def track_action(device_id, action_name, *args, **kwargs):
            if action_name == "read":
                reads.append((device_id, time.monotonic(), kwargs.get("background", False)))
            return await run_device_action(device_id, action_name, *args, **kwargs)

        with patch.object(main, "run_device_action", side_effect=track_action):
            device = self.request("POST", "/api/devices", {"kind": "dht22", "name": "Temperature", "pin": 17})
            ident = device["id"]
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and main.manager.describe(ident)["reading_at"] is None:
                time.sleep(.025)
            initial = main.manager.describe(ident)["reading_at"]
            self.assertIsNotNone(initial)
            self.assertGreater(main.manager.describe(ident)["ports"]["temperature_c"], 20)
            trigger = {"device_id": ident, "capability": "__threshold",
                       "inputs": {"port": "temperature_c", "direction": "above", "value": 20, "reset": 19, "seconds": 0}}
            first = self.workflow(trigger, action)
            second = self.workflow(trigger, action)
            completed = self.workflow({"device_id": ident, "capability": "completed_read"}, action)
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if all(self.request("GET", f"/api/workflows/{flow['id']}/runs") for flow in (first, second)):
                    break
                time.sleep(.025)
            for flow in (first, second):
                self.assertTrue(self.request("GET", f"/api/workflows/{flow['id']}/runs"))
                self.request("POST", f"/api/workflows/{flow['id']}/pause")
            last = main.manager.describe(ident)["reading_at"]
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and main.manager.describe(ident)["reading_at"] == last:
                time.sleep(.025)
            self.assertGreater(main.manager.describe(ident)["reading_at"], last)
            started = [at for device, at, _ in reads if device == ident]
            self.assertGreaterEqual(len(started), 2)
            self.assertTrue(all(background for device, _, background in reads if device == ident))
            # Both workflows share the sensor's two-second sampling cadence.
            for before, after in zip(started, started[1:]):
                self.assertGreaterEqual(after - before, 1.8)
            self.assertEqual(self.request("GET", f"/api/workflows/{completed['id']}/runs"), [])
