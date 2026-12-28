import time
from backend.runtime import service as main
from tests.api import MockApiTestCase


class PluginRuntimeTests(MockApiTestCase):
    def test_rc522_polls_and_triggers_once_per_tag_presentation(self):
        reader = self.request("POST", "/api/devices", {
            "kind": "rc522", "name": "Reader", "pins": [10, 9, 11, 8, 25],
        })
        ident = reader["id"]
        led = self.request("POST", "/api/devices", {"kind": "led", "name": "Alert", "pin": 18})
        flow = self.workflow({"device_id": ident, "capability": "tag_scanned"},
                             {"device_id": led["id"], "capability": "on"})
        completed = self.workflow({"device_id": ident, "capability": "completed_scan_tag"},
                                  {"device_id": led["id"], "capability": "on"})
        runs_path = f"/api/workflows/{flow['id']}/runs"
        completed_runs_path = f"/api/workflows/{completed['id']}/runs"

        def present(uid):
            self.request("POST", f"/api/devices/{ident}/actions", {
                "action": "_simulate_tag", "parameters": {"uid": uid},
            })

        uid = "04123456789ABC"
        present(uid)
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline and not self.request("GET", runs_path):
            time.sleep(.025)
        self.assertEqual(main.manager.describe(ident)["ports"]["uid"], uid)
        time.sleep(.45)
        self.assertEqual(self.request("GET", completed_runs_path), [])
        scan = self.request("POST", f"/api/devices/{ident}/actions", {"action": "scan_tag"})
        self.assertEqual(scan["action_result"], {"uid": uid})
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline and not self.request("GET", completed_runs_path):
            time.sleep(.025)
        self.assertEqual(len(self.request("GET", completed_runs_path)), 1)
        self.assertEqual(len(self.request("GET", runs_path)), 1)
        present(None)
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline and main.manager.describe(ident)["ports"]["uid"] is not None:
            time.sleep(.025)
        self.assertIsNone(main.manager.describe(ident)["ports"]["uid"])
        present(uid)
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline and len(self.request("GET", runs_path)) < 2:
            time.sleep(.025)
        self.assertEqual(len(self.request("GET", runs_path)), 2)

    def test_rc522_block_actions_validate_target_and_skip_sector_trailers(self):
        reader = self.request("POST", "/api/devices", {
            "kind": "rc522", "name": "Reader", "pins": [10, 9, 11, 8, 25],
            "options": {"key": "123456ABCDEF"},
        })
        listed = next(device for device in self.request("GET", "/api/devices") if device["id"] == reader["id"])
        self.assertNotIn("key", listed["options"])
        self.assertEqual(listed["configured_secret_options"], ["key"])
        self.request("PUT", f"/api/devices/{reader['id']}", {
            "kind": "rc522", "name": "Renamed reader", "pins": [10, 9, 11, 8, 25],
            "options": {"key_type": "B"},
        })
        listed = next(device for device in self.request("GET", "/api/devices") if device["id"] == reader["id"])
        self.assertNotIn("key", listed["options"])
        self.assertEqual(listed["configured_secret_options"], ["key"])
        path = f"/api/devices/{reader['id']}/actions"
        uid = "04123456789ABC"
        no_tag = self.client.post(path, json={"action": "read_presented_blocks", "parameters": {}})
        self.assertEqual(no_tag.status_code, 422)
        self.assertEqual(no_tag.json()["detail"], "Present a tag to the reader")
        self.request("POST", path, {"action": "_simulate_tag", "parameters": {"uid": uid}})

        def action(name, **parameters):
            return self.request("POST", path, {"action": name, "parameters": parameters})["action_result"]

        self.assertEqual(action("scan_tag"), {"uid": uid})
        data = "A5" * 16 + "5A" * 16
        written = action("write_blocks", uid=uid, block=2, data_hex=data)
        self.assertEqual(written, {"uid": uid, "blocks": [2, 4], "data_hex": data})
        self.assertEqual(action("read_blocks", uid=uid, block=2, count=2), {**written, "text": None})
        for parameters in ({"uid": "11223344", "block": 2}, {"uid": uid, "block": 3},
                           {"uid": uid, "block": 62, "count": 2}):
            response = self.client.post(path, json={"action": "clear_blocks", "parameters": parameters})
            self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(action("read_blocks", uid=uid, block=2, count=2), {**written, "text": None})
        self.assertEqual(action("clear_blocks", uid=uid, block=2)["data_hex"], "00" * 16)
        self.assertEqual(action("read_blocks", uid=uid, block=2, count=2)["data_hex"], "00" * 16 + "5A" * 16)
        self.assertEqual(action("write_presented_blocks", block=2, data_hex=data), written)
        self.assertEqual(action("read_presented_blocks", block=2, count=2), {**written, "text": None})
        message = "123456789012345é café"
        text_write = action("write_presented_blocks", block=2, text=message)
        self.assertEqual(text_write["blocks"], [2, 4])
        self.assertEqual(text_write["data_hex"], message.encode("utf-8").ljust(32, b"\x00").hex().upper())
        self.assertEqual(action("read_presented_blocks", block=2, count=2), {**text_write, "text": message})
        for inputs in ({}, {"text": "replacement", "data_hex": data}):
            response = self.client.post(path, json={"action": "write_presented_blocks", "parameters": inputs})
            self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(action("read_blocks", uid=uid, block=2, count=2)["text"], message)
        self.assertEqual(action("set_antenna", enabled=False), {"antenna_enabled": False})
        self.assertEqual(action("scan_tag"), {"uid": None})
        self.assertEqual(action("reset_reader"), {"antenna_enabled": True})
        self.assertEqual(action("scan_tag"), {"uid": uid})
