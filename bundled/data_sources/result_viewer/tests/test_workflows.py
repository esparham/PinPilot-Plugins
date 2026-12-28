from backend.runtime import service as main
from unittest.mock import patch

from tests.api import MockApiTestCase


class PluginTests(MockApiTestCase):
    def test_result_viewer_source_publishes_only_live_results(self):
        viewer = self.request("POST", "devices/result-viewer")["id"]
        self.assertEqual(self.request("POST", "devices/result-viewer")["id"], viewer)
        devices = self.request("GET", "devices")
        self.assertEqual([(device["id"], device["direction"]) for device in devices], [(viewer, "source")])
        self.assertEqual(main.manager.definition(viewer).events, ())
        response = {"status_code": 200, "response_body": {"token": "private", "count": 3}}
        draft = {"name": "View response", "steps": [
            {"id": "trigger", "kind": "trigger", "capability": "manual"},
            {"id": "response", "kind": "fields", "after": "trigger", "inputs": response},
            {"id": "view", "kind": "action", "after": "response", "device_id": viewer, "capability": "show_result",
             "inputs": {"value": {"$ref": {"step": "response", "path": ["result", "response_body", "token"]}}}},
        ]}
        workflow = self.request("POST", "workflows", json=draft)
        path = f"workflows/{workflow['id']}"
        self.request("POST", path + "/publish", json={"revision": workflow["revision"]})
        with patch.object(main, "enqueue_event") as enqueue:
            self.request("POST", path + "/run")
        enqueue.assert_not_called()
        step = self.request("GET", path + "/runs")[0]["steps"]["view"]
        self.assertEqual(step["name"], "Show result")
        self.assertEqual(step["output"]["result"], {"value": "[redacted]"})
        self.assertNotIn("inputs", step)
        self.assertEqual(self.request("GET", "devices")[0]["ports"], {"value": "[redacted]"})

        draft["steps"][2]["inputs"]["value"]["$ref"]["path"][-1] = "count"
        test = self.request("POST", "workflows/test", json={"draft": draft, "mode": "workflow"})
        self.assertEqual(test["steps"]["view"]["output"]["result"], {"value": 3})
        self.assertEqual(self.request("GET", "devices")[0]["ports"], {"value": "[redacted]"})
