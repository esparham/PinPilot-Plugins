from backend.plugins import v2

from tests.api import MockApiTestCase


class PluginTests(MockApiTestCase):
    def test_device_ui_metadata_matches_catalog_and_configured_contract(self):
        catalog = {item["kind"]: item for item in self.request("GET", "board")["devices"]}
        device = self.request("POST", "devices", json={"name": "Color", "kind": "rgb_led", "pins": [17, 22, 23]})
        for key in ("controls", "pin_ui"):
            self.assertEqual(device["definition"][key], catalog["rgb_led"][key])
        control = next(item for item in device["definition"]["controls"] if item["type"] == "color")
        updated = self.action(device["id"], control["action"], **{control["parameter"]: "#ff0000"})
        self.assertEqual(updated["ports"][control["output"]], [1, 0, 0])
        with self.assertRaisesRegex(ValueError, "must reference a declared action"):
            v2._control_specs([{"action": "missing"}], [], [], "controls")
