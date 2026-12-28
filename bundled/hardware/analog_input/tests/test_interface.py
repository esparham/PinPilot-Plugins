from tests.hardware import MockHardwareTestCase


class PluginTests(MockHardwareTestCase):
    def test_action_via_pico(self):
        self.connect_to_pico("analog_input", endpoints=["GP26"])
        result = self.manager.execute_action("device", "read", {})
        self.assertEqual(result["ports"]["level"], 0)
