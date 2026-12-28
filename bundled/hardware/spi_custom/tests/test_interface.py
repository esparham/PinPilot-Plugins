from tests.hardware import MockHardwareTestCase


class PluginTests(MockHardwareTestCase):
    def test_action_via_pico(self):
        self.connect_to_pico("spi_custom")
        result = self.manager.execute_action("device", "transfer_register", {'register': 0})
        self.assertTrue(result["available"])
