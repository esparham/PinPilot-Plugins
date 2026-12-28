from backend.runtime import service as main
from unittest.mock import patch
import os
import shutil
import unittest

from tests.api import MockApiTestCase


class PluginTests(MockApiTestCase):
    def test_inline_script_preview_manual_run_and_workflow_binding(self):
        options = {
            "code": """function run(input) {
                return input?.value === 7 ? { "answer value": input.value * 2 }
                    : { answer: input === null ? null : input.value * 2, network: typeof fetch, ok: null };
            }""",
            "input": {"value": 3},
            "output_names": ["legacy_output"],
        }
        preview = self.request("POST", "plugin-packages/preview/script_source", json={"options": options})
        self.assertEqual(preview["preview"], {"answer": None, "network": "undefined", "ok": None})
        source = self.device("script_source", options=options)
        device = next(device for device in self.request("GET", "devices") if device["id"] == source)
        self.assertNotIn("input", device["options"])
        definition = device["definition"]
        self.assertNotIn("input", {field["name"] for field in definition["options_schema"]})
        spec = next(action for action in definition["actions"] if action["name"] == "run")
        self.assertEqual([field["name"] for field in spec["parameters"]], ["input"])
        bound_preview = self.request("POST", "plugin-packages/preview/script_source", json={
            "options": options, "instance_id": source, "input": {"value": 7},
        })
        self.assertEqual(bound_preview["preview"], {"answer value": 14})
        manual = self.action(source, "run")
        self.assertEqual(manual["action_result"], preview["preview"])
        self.assertEqual(manual["ports"], preview["preview"])

        source_result = {"$ref": {"step": "script", "path": ["result", "answer value"]}}
        draft = {"name": "Run calculation", "steps": [
            {"id": "start", "kind": "trigger", "capability": "manual"},
            {"id": "values", "kind": "fields", "after": "start", "inputs": {"value": 7}},
            {"id": "script", "kind": "action", "after": "values", "device_id": source, "capability": "run",
             "inputs": {"input": {"$ref": {"step": "values", "path": ["result"]}}}},
            {"id": "finish", "kind": "fields", "after": "script", "inputs": {"answer": source_result}},
        ]}
        result = self.request("POST", "workflows/test", json={"draft": draft, "mode": "workflow"})
        self.assertEqual(result["status"], "succeeded", result)
        self.assertEqual(result["steps"]["finish"]["output"]["result"], {"answer": 14})
        self.assertEqual(main.manager.describe(source)["ports"], preview["preview"])

        invalid = self.client.post("/api/plugin-packages/preview/script_source", json={
            "options": {**options, "code": "function run(input) { return 1; }"},
        })
        self.assertEqual(invalid.status_code, 422)
        self.assertIn("must return a JSON object", invalid.json()["detail"])

    @unittest.skipUnless(shutil.which("node"), "Node.js is required for the Node runtime test")
    def test_node_script_uses_require_import_and_host_modules(self):
        modules = self.folder / "node_modules" / "script-fixture"
        modules.mkdir(parents=True)
        (modules / "index.js").write_text("module.exports = value => value * 2;")
        (self.folder / "text.txt").write_text("fixture")
        options = {"runtime": "node", "code": """
import { readFile } from 'node:fs/promises';
const double = require('script-fixture');
async function run(input) {
  const file = await readFile('text.txt', 'utf8');
  return { value: double(input.value), file };
}
"""}
        url = "plugin-packages/preview/script_source"
        with patch.dict(os.environ, {"PINPILOT_ENABLE_NODE_SCRIPTS": "0"}):
            disabled = self.client.post(f"/api/{url}", json={"options": options})
            self.assertEqual(disabled.status_code, 422)
            self.assertIn("Node.js scripts are disabled", disabled.json()["detail"])
        with patch.dict(os.environ, {
            "PINPILOT_ENABLE_NODE_SCRIPTS": "1", "PINPILOT_NODE_SCRIPT_DIR": str(self.folder),
        }):
            preview = self.request("POST", url, json={"options": options, "input": {"value": 4}})
            self.assertEqual(preview["preview"], {"value": 8, "file": "fixture"})
            source = self.device("script_source", options=options)
            result = self.action(source, "run", input={"value": 6})
            self.assertEqual(result["action_result"], {"value": 12, "file": "fixture"})

    def test_python_script_previews_publishes_and_passes_workflow_data(self):
        options = {"runtime": "python", "code": """
from statistics import mean

async def run(input):
    print("Running calculation")
    return {"average": mean(input["numbers"]), "numbers": input["numbers"]}
"""}
        url = "plugin-packages/preview/script_source"
        with patch.dict(os.environ, {"PINPILOT_ENABLE_PYTHON_SCRIPTS": "0"}):
            disabled = self.client.post(f"/api/{url}", json={"options": options})
            self.assertEqual(disabled.status_code, 422)
            self.assertIn("Python scripts are disabled", disabled.json()["detail"])
        with patch.dict(os.environ, {"PINPILOT_ENABLE_PYTHON_SCRIPTS": "1"}):
            preview = self.request("POST", url, json={"options": options, "input": {"numbers": [2, 4]}})
            self.assertEqual(preview["preview"], {"average": 3, "numbers": [2, 4]})
            invalid = self.client.post(f"/api/{url}", json={
                "options": {**options, "code": "def run(input):\n    return [1, 2]"},
            })
            self.assertEqual(invalid.status_code, 422)
            self.assertIn("must return a JSON object", invalid.json()["detail"])
            saved = {**options, "inactive_code": "function run(input) { return { javascript: true }; }"}
            source = self.device("script_source", options=saved)
            devices = self.request("GET", "devices")
            self.assertEqual(next(device for device in devices if device["id"] == source)["options"], saved)
            self.assertEqual(self.action(source, "run", input={"numbers": [2, 4]})["ports"], preview["preview"])
            draft = {"name": "Run Python", "steps": [
                {"id": "start", "kind": "trigger", "capability": "manual"},
                {"id": "values", "kind": "fields", "after": "start", "inputs": {"numbers": [6, 8]}},
                {"id": "script", "kind": "action", "after": "values", "device_id": source, "capability": "run",
                 "inputs": {"input": {"$ref": {"step": "values", "path": ["result"]}}}},
                {"id": "finish", "kind": "fields", "after": "script",
                 "inputs": {"answer": {"$ref": {"step": "script", "path": ["result", "average"]}}}},
            ]}
            result = self.request("POST", "workflows/test", json={"draft": draft, "mode": "workflow"})
            self.assertEqual(result["status"], "succeeded", result)
            self.assertEqual(result["steps"]["finish"]["output"]["result"], {"answer": 7})
