from datetime import datetime

from tests.api import MockApiTestCase


class PluginTests(MockApiTestCase):
    def test_clock_and_temperature_can_be_read_by_workflow_steps(self):
        temperature_file = self.folder / "temperature"
        temperature_file.write_text("42750\n")
        clock = self.device("system_clock", options={"timezone": "utc"})
        temperature = self.device("cpu_temperature", options={"path": str(temperature_file)})
        draft = {"name": "Read system status", "steps": [
            {"id": "start", "kind": "trigger", "capability": "manual"},
            {"id": "clock", "kind": "action", "after": "start", "device_id": clock, "capability": "read"},
            {"id": "cpu", "kind": "action", "after": "clock", "device_id": temperature, "capability": "read"},
            {"id": "status", "kind": "fields", "after": "cpu", "inputs": {
                "time": {"$ref": {"step": "clock", "path": ["result", "iso_time"]}},
                "temperature": {"$ref": {"step": "cpu", "path": ["result", "temperature_c"]}},
            }},
        ]}
        result = self.request("POST", "workflows/test", json={"draft": draft, "mode": "workflow"})
        self.assertEqual(result["status"], "succeeded", result)
        status = result["steps"]["status"]["output"]["result"]
        self.assertEqual(datetime.fromisoformat(status["time"]).utcoffset().total_seconds(), 0)
        self.assertEqual(status["temperature"], 42.75)
