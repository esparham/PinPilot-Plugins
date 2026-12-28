from unittest.mock import patch
import os
import shutil

from tests.api import MockApiTestCase


class PluginTests(MockApiTestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            "PINPILOT_ENABLE_NODE_SCRIPTS": "1", "PINPILOT_ENABLE_PYTHON_SCRIPTS": "1",
        }))
        super().setUp()

    def test_script_helpers_in_preview_and_saved_workflow(self):
        runtimes = [
            ("quickjs", "function run() { return {value: expand(3)} }",
             [("double.js", "const double = n => n * 2;  // helper"),
              ("expand.js", "const expand = n => double(n) + 1;")]),
            ("python", "from expand import expand\ndef run(data): return {'value': expand(3)}",
             [("double.py", "def double(n): return n * 2"),
              ("expand.py", "from double import double\ndef expand(n): return double(n) + 1")]),
        ]
        if shutil.which("node"):
            runtimes.append(
                ("node", "import { expand } from './expand.mjs'; function run() { return {value: expand(3)} }",
                 [("double.mjs", "export const double = n => n * 2;"),
                  ("expand.mjs", "import { double } from './double.mjs'; export const expand = n => double(n) + 1;")])
            )
        for runtime, code, helpers in runtimes:
            with self.subTest(runtime=runtime):
                options = {"runtime": runtime, "code": code, "helper_files": {
                    runtime: [{"name": name, "code": source} for name, source in helpers],
                }}
                url = "/api/plugin-packages/preview/script_source"
                self.assertEqual(self.request("POST", url, {"options": options})["preview"], {"value": 7})
                device = self.request("POST", "/api/devices", {
                    "kind": "script_source", "name": f"{runtime} multi-file script", "options": options,
                })
                flow = self.workflow({"capability": "manual"}, {"device_id": device["id"], "capability": "run"})
                step = self.request("POST", f"/api/workflows/{flow['id']}/run")["steps"]["action"]
                self.assertEqual(step["status"], "succeeded", step)
                self.assertEqual(step["output"]["result"], {"value": 7})
                options["helper_files"][runtime][0]["name"] = "../" + helpers[0][0]
                response = self.client.post(url, json={"options": options})
                self.assertEqual(response.status_code, 422, response.text)
                self.assertIn("Invalid", response.json()["detail"])
