from backend.runtime import service as main
import time

from tests.api import MockApiTestCase


class PluginTests(MockApiTestCase):
    def test_pico_analog_ports_can_trigger_workflows_at_different_cadences(self):
        pico = self.request("POST", "/api/devices", {"kind": "pico_interface", "name": "Pico",
                            "options": {"monitor_analog": ["GP26", "GP28"], "monitor_gpio": "GP2"}})
        led = self.request("POST", "/api/devices", {"kind": "led", "name": "Alert", "pin": 18})
        action = {"device_id": led["id"], "capability": "on"}
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            if main.manager.describe(pico["id"])["reading_at"] is not None:
                break
            time.sleep(.025)
        previous = main.manager.describe(pico["id"])["reading_at"]
        self.assertIsNotNone(previous)
        self.assertEqual(set(main.manager.describe(pico["id"])["ports"]), {"GP26", "GP28"})
        listed = {device["id"]: device for device in self.request("GET", "/api/devices")}
        self.assertEqual({field["name"] for field in listed[pico["id"]]["configured_outputs"]}, {"GP26", "GP28"})
        self.assertEqual(listed[pico["id"]]["options"]["monitor_analog"], ["GP26", "GP28"])
        flows = []
        for port, cadence in (("GP26", 1), ("GP28", 60)):
            flows.append(self.workflow({"device_id": pico["id"], "capability": "__threshold", "inputs": {
                "port": port, "direction": "below", "value": 0.2, "reset": 0.4, "seconds": 0,
                "sample_seconds": cadence,
            }}, action))
        previous = main.manager.describe(pico["id"])["reading_at"]
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            runs = [self.request("GET", f"/api/workflows/{flow['id']}/runs") for flow in flows]
            if all(runs) and main.manager.describe(pico["id"])["reading_at"] > previous:
                break
            time.sleep(.05)
        self.assertTrue(all(runs))
        self.assertGreater(main.manager.describe(pico["id"])["reading_at"], previous)
