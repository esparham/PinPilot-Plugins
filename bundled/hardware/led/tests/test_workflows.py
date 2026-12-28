from tests.api import MockApiTestCase


class PluginTests(MockApiTestCase):
    def test_legacy_output_endpoint_sets_brightness(self):
        led = self.device("led", pins=[18])
        dimmed = self.request("POST", f"devices/{led}/output", json={"value": .25})
        self.assertEqual(dimmed["ports"]["value"], .25)
