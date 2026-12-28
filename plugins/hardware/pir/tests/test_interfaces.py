from tests.hardware import MockHardwareTestCase


class HardwareInterfaceTests(MockHardwareTestCase):
    def test_action_via_pico(self):
        self.connect_to_pico("pir")
        reading = self.manager.execute_action("device", "_poll_interface")
        self.assertEqual(reading["ports"]["value"], False)
