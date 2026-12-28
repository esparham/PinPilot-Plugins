from tests.hardware import MockHardwareTestCase


class PluginTests(MockHardwareTestCase):
    def test_action_via_pico(self):
        self.connect_to_pico("i2c_custom")
        result = self.manager.execute_action("device", "read_register", {'register': 0, 'length': 1})
        self.assertTrue(result["available"])
