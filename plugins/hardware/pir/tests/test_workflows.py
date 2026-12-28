from backend.runtime import service as main
from tests.api import MockApiTestCase


class PluginWorkflowTests(MockApiTestCase):
    def test_device_status_uses_a_declared_output_and_is_exposed_to_the_ui(self):
        device = self.request("POST", "devices", json={"name": "Motion", "kind": "pir", "pin": 17})
        self.assertEqual(device["definition"]["status"], {
            "output": "value", "labels": {"true": {"en": "Motion detected", "de": "Bewegung erkannt"},
                       "false": {"en": "No motion", "de": "Keine Bewegung"}},
        })

    def test_motion_trigger_draft_uses_the_last_matching_sensor_event(self):
        sensor = self.device("pir", pin=17)
        viewer = self.request("POST", "devices/result-viewer")["id"]
        draft = {"name": "View motion", "steps": [
            {"id": "trigger", "kind": "trigger", "device_id": sensor, "capability": "motion"},
            {"id": "action", "kind": "action", "after": "trigger", "device_id": viewer,
             "capability": "show_result", "inputs": {"value": self.event_value("value")}},
        ]}
        self.action(sensor, "_simulate", pressed=True)
        self.wait_for(lambda: (sensor, "motion") in main.workflows.trigger_samples)
        self.action(sensor, "_simulate", pressed=False)
        self.wait_for(lambda: (sensor, "clear") in main.workflows.trigger_samples)
        run = self.request("POST", "workflows/test", json={"draft": draft, "mode": "through", "step_id": "action"})
        self.assertEqual(run["steps"]["action"]["output"]["result"], {"value": True})
