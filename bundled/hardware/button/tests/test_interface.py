from tests.hardware import MockHardwareTestCase


class PluginTests(MockHardwareTestCase):
    def test_action_via_pico(self):
        self.connect_to_pico("button")
        result = self.manager.execute_action("device", "_poll_interface", {})
        self.assertEqual(result["ports"]["value"], False)
