"""Mock API and workflow fixtures for add-on integration tests."""
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import main as application
from backend.runtime import service as main
from backend.devices.hardware import HardwareManager
from backend.security.auth import require_user


class MockApiTestCase(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.folder = Path(folder)
        self.enterContext(patch.dict(os.environ, {
            "PINPILOT_DB_PATH": str(self.folder / "pinpilot.db"),
            "PINPILOT_PLUGIN_DIR": str(self.folder / "plugins"),
        }))
        self.enterContext(patch.object(main, "manager", HardwareManager("mock")))
        self.enterContext(patch.dict(application.api.dependency_overrides, {require_user: lambda: "test"}))
        self.client = self.enterContext(TestClient(application.api))

    def request(self, method, path, body=None, **kwargs):
        path = "/api/" + path.removeprefix("/api/")
        response = self.client.request(method, path, json=kwargs.pop("json", body), **kwargs)
        self.assertLess(response.status_code, 300, response.text)
        return response.json()

    def device(self, kind, **kwargs):
        return self.request("POST", "devices", json={"name": kind, "kind": kind, **kwargs})["id"]

    def publish_workflow(self, source, event, target, action, inputs=None, condition=None):
        steps = [{"id": "trigger", "kind": "trigger", "device_id": source, "capability": event}]
        if condition:
            steps.append({"id": "condition", "kind": "if", "after": "trigger", "comparison": "eq",
                          "inputs": {"left": self.event_value(condition[0]), "right": condition[1]}})
        steps.append({"id": "action", "kind": "action", "after": steps[-1]["id"],
                      "route": "true" if condition else "next", "device_id": target,
                      "capability": action, "inputs": inputs or {}})
        draft = self.request("POST", "workflows", json={"name": f"{event} to {action}", "steps": steps})
        return self.request("POST", f"workflows/{draft['id']}/publish", json={"revision": draft["revision"]})

    @staticmethod
    def event_value(name):
        return {"$ref": {"step": "trigger", "path": ["payload", name]}}

    def action(self, device, action, **parameters):
        return self.request("POST", f"devices/{device}/actions", json={"action": action, "parameters": parameters})

    def wait_for(self, predicate):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(.025)
        self.fail("Automation did not reach the expected state")

    def workflow(self, trigger, action):
        draft = self.request("POST", "workflows", json={"name": "Fixture", "steps": [
            {"id": "trigger", "kind": "trigger", **trigger},
            {"id": "action", "kind": "action", "after": "trigger", **action},
        ]})
        return self.request("POST", f"workflows/{draft['id']}/publish", json={"revision": draft["revision"]})
