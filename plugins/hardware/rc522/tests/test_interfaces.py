from tests.hardware import MockHardwareTestCase


class HardwareInterfaceTests(MockHardwareTestCase):
    def test_action_via_pico(self):
        self.connect_to_pico("rc522")
        reading = self.manager.execute_action("device", "scan_tag")
        self.assertEqual(reading["ports"]["uid"], None)
