from backend.runtime import service as main
import time

from tests.api import MockApiTestCase


class PluginTests(MockApiTestCase):
    def test_system_monitor_samples_without_a_workflow(self):
        device = self.request("POST", "/api/devices", {"kind": "system_monitor", "name": "Host"})
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            state = main.manager.describe(device["id"])
            if state["reading_at"] is not None:
                break
            time.sleep(.025)
        self.assertIsNotNone(state["reading_at"])
        self.assertGreater(state["ports"]["uptime_seconds"], 0)
