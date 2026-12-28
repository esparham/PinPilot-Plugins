from tests.hardware import MockHardwareTestCase


class HardwareInterfaceTests(MockHardwareTestCase):
    def test_action_via_pico(self):
        self.connect_to_pico("buzzer")
        reading = self.manager.execute_action("device", "toggle")
        self.assertEqual(reading["ports"]["value"], True)

    def test_action_via_shift_register(self):
        self.connect_to_shift_register("buzzer")
        self.manager.execute_action("device", "on")
