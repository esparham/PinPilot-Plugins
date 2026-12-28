from tests.hardware import MockHardwareTestCase


class HardwareInterfaceTests(MockHardwareTestCase):
    def test_move_display_and_claim_outputs(self):
        hardware = self.manager
        kind = "led_char_display"
        hardware.add_device("display", kind, {"pins": [5, 6, 12, 13, 16, 17, 18, 19]})
        hardware.execute_action("display", "write_text", {"text": "7"})
        hardware.add_device("register", "shift_register_74hc595", {"pins": [20, 21, 22]})
        config = {"connection": {"interface_id": "register", "terminals": dict(
            zip(("A", "B", "C", "D", "E", "F", "G", "DP"), (f"Q{i}" for i in range(8))))}}
        hardware.add_device("display", kind, config)
        self.assertEqual(hardware.execute_action("display", "write_text", {"text": "7"})["ports"], {"value": "7"})
        with self.assertRaisesRegex(ValueError, "already assigned"):
            hardware.add_device("other", kind, config)
