from backend.runtime import service as main
from tests.api import MockApiTestCase


class PluginWorkflowTests(MockApiTestCase):
    def test_infrared_code_reaches_result_viewer_in_draft_and_live_runs(self):
        receiver = self.device("infrared_receiver", pin=17)
        viewer = self.request("POST", "devices/result-viewer")["id"]
        event = next(event for event in main.manager.definition(receiver).events
                     if event["name"] == "button_pressed")
        self.assertTrue(event["sample_from_outputs"])
        workflow = self.publish_workflow(receiver, "button_pressed", viewer, "show_result",
                                         {"value": self.event_value("code")})
        draft_test = {"draft": workflow["draft"], "mode": "through", "step_id": "action"}
        missing = self.request("POST", "workflows/test", json=draft_test)
        self.assertIn("Capture an event or enter a sample", missing["steps"]["action"]["error"])
        reading = {**draft_test, "fallback_sample": {"code": "0x5678"}}
        fallback = self.request("POST", "workflows/test", json=reading)
        self.assertEqual(fallback["steps"]["action"]["output"]["result"], {"value": "0x5678"})

        sample = {"code": "0xff629d"}
        self.client.portal.call(main.dispatch_event, receiver, "button_pressed", sample)
        runs = self.request("GET", f"workflows/{workflow['id']}/runs")
        self.assertEqual(runs[0]["steps"]["action"]["output"]["result"], {"value": sample["code"]})
        self.assertEqual(main.manager.describe(viewer)["ports"], {"value": sample["code"]})

        self.client.portal.call(main.dispatch_event, receiver, "value_changed", {"code": "0x9999"})
        self.client.portal.call(main.dispatch_event, receiver, "button_pressed", {})
        runs = self.request("GET", f"workflows/{workflow['id']}/runs")
        self.assertEqual(runs[0]["status"], "failed")
        run = self.request("POST", "workflows/test", json=reading)
        self.assertEqual(run["steps"]["action"]["output"]["result"], {"value": sample["code"]})
        explicit = self.request("POST", "workflows/test", json={**draft_test, "sample": {"code": "0x1234"}})
        self.assertEqual(explicit["steps"]["action"]["output"]["result"], {"value": "0x1234"})
