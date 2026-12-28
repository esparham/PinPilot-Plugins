from tests.hardware import MockHardwareTestCase


class HardwareInterfaceTests(MockHardwareTestCase):
    def test_dht_over_pico(self):
        hardware = self.manager
        hardware.add_device("pico", "pico_interface", {})
        hardware.add_device("temperature", "dht22", {"connection": {
            "interface_id": "pico", "terminals": {"DATA": "GP12"},
        }})
        self.assertEqual(hardware.execute_action("temperature", "read")["action_result"]["temperature_c"], 22.0)
