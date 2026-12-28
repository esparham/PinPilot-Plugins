from tests.hardware import MockHardwareTestCase


class HardwareInterfaceTests(MockHardwareTestCase):
    def test_action_via_pico(self):
        self.connect_to_pico("led_board")
        reading = self.manager.execute_action("device", "on")
        self.assertEqual(reading["ports"]["value"], [1, 1, 1, 1, 1])

    def test_action_via_shift_register(self):
        self.connect_to_shift_register("led_board")
        self.manager.execute_action("device", "on")
