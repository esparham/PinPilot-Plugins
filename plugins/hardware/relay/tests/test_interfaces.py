from backend.plugins.v2 import KINDS
from tests.hardware import MockHardwareTestCase


class HardwareInterfaceTests(MockHardwareTestCase):
    def test_pico_pin_monitor_tracks_remote_output_changes(self):
        self.manager.add_device("pico", "pico_interface", {})
        self.manager.add_device("relay", "relay", {"connection": {
            "interface_id": "pico", "terminals": {"SIGNAL": "GP2"},
        }})
        self.addCleanup(KINDS["relay"].close)
        for action in ("on", "off"):
            self.manager.execute_action("relay", action)
            snapshot = self.manager.pin_states("pico")
            self.assertEqual(snapshot["status"], "ready")
            self.assertTrue(snapshot["simulated"])
            self.assertEqual(snapshot["pins"]["GP2"]["level"], action == "on")

    def test_action_via_pico(self):
        self.connect_to_pico("relay")
        reading = self.manager.execute_action("device", "on")
        self.assertEqual(reading["ports"]["value"], True)

    def test_action_via_shift_register(self):
        self.connect_to_shift_register("relay")
        self.manager.execute_action("device", "on")
