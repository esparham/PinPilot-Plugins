from backend.plugins.v2 import READ_STATE

from tests.hardware import MockHardwareTestCase


class PluginTests(MockHardwareTestCase):
    def test_led_uses_binary_controls_with_shift_register(self):
        hardware = self.manager
        hardware.add_device("register", "shift_register_74hc595", {"pins": [20, 21, 22]})
        outputs = dict.fromkeys((f"Q{i}" for i in range(8)), False)
        self.assertEqual(hardware.execute_action("register", READ_STATE)["action_result"], {"latched_outputs": outputs})
        for name, pin in (("indicator", "Q0"), ("status", "Q1")):
            hardware.add_device(name, "led", {"connection": {
                "interface_id": "register", "terminals": {"SIGNAL": pin},
            }})
        self.assertEqual(hardware.execute_action("indicator", "on")["ports"], {"value": 1.0})
        self.assertEqual(hardware.execute_action("status", "toggle")["ports"], {"value": 1.0})
        self.assertEqual(hardware.execute_action("indicator", "off")["ports"], {"value": 0.0})
        self.assertEqual(hardware.describe("status")["ports"], {"value": 1.0})
        outputs["Q1"] = True
        self.assertEqual(hardware.execute_action("register", READ_STATE)["action_result"], {"latched_outputs": outputs})
        self.assertEqual([control["type"] for control in hardware.definition("indicator").controls], ["toggle"])
        with self.assertRaisesRegex(ValueError, "Unknown action: set_brightness"):
            hardware.execute_action("indicator", "set_brightness", {"brightness": 0.5})
