from backend.plugins.v2 import KINDS

from tests.hardware import MockHardwareTestCase


class PluginTests(MockHardwareTestCase):
    def test_rgb_led_uses_shift_register(self):
        hardware = self.manager
        hardware.add_device("register", "shift_register_74hc595", {"pins": [20, 21, 22]})
        package = KINDS["rgb_led"]
        self.addCleanup(package.close)
        terminals = package.contract("rgb_led").terminals
        hardware.add_device("digital", "rgb_led", {"connection": {"interface_id": "register", "terminals": {
            terminal["id"]: f"Q{i}" for i, terminal in enumerate(terminals)
        }}})
        hardware.execute_action("digital", "set_color", {"color": "#ff00ff"})
        self.assertEqual(hardware.describe("digital")["ports"]["value"], [1, 0, 1])
        self.assertNotIn("hue_up", [action["name"] for action in hardware.definition("digital").actions])
        with self.assertRaisesRegex(ValueError, "fully on or off"):
            hardware.execute_action("digital", "set_color", {"color": "#aaaaaa"})

    def test_action_via_pico(self):
        self.connect_to_pico("rgb_led")
        result = self.manager.execute_action("device", "set_color", {'color': '#807020'})
        self.assertEqual(result["ports"]["value"], [0.5019607843137255, 0.4392156862745098, 0.12549019607843137])
