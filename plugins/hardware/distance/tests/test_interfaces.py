from tests.hardware import MockHardwareTestCase


class HardwareInterfaceTests(MockHardwareTestCase):
    def test_action_via_pico(self):
        self.connect_to_pico("distance")
        reading = self.manager.execute_action("device", "read")
        self.assertEqual(reading["ports"]["distance_m"], 0.343)
