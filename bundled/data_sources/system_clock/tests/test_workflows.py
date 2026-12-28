import time

from tests.api import MockApiTestCase


class PluginTests(MockApiTestCase):
    def test_clock_history_records_explicit_reads_at_their_observation_time(self):
        device = self.request("POST", "/api/devices", {"kind": "system_clock", "name": "Clock"})
        ident = device["id"]
        path = f"/api/sensors/{ident}/timestamp/history"
        self.request("PUT", path, {"enabled": True, "interval_seconds": 1})
        self.assertEqual(self.request("GET", path)["samples"], [])
        observed = self.request("POST", f"/api/devices/{ident}/actions", {"action": "read"})
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if self.request("GET", path)["samples"]:
                break
            time.sleep(.05)
        time.sleep(1.05)
        samples = self.request("GET", path)["samples"]
        self.assertEqual(len(samples), 1)
        self.assertEqual(samples[0]["at"], observed["last_read_at"])
        self.assertEqual(samples[0]["value"], observed["action_result"]["timestamp"])
