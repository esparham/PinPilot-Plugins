from backend.plugins.v2 import KINDS
from tests.hardware import MockHardwareTestCase


class HardwareInterfaceTests(MockHardwareTestCase):
    def test_servo_angle_and_position_share_calibration(self):
        self.addCleanup(KINDS["servo"].close)
        hardware = self.manager
        hardware.add_device("arm", "servo", {"pins": [18], "options": {
            "min_angle": 0, "max_angle": 180, "min_pulse_width": 0.0006, "max_pulse_width": 0.0024,
        }})
        self.assertEqual(hardware.describe("arm")["ports"], {"value": 0, "angle": 90})
        self.assertEqual(hardware.execute_action("arm", "set_angle", {"angle": 135})["ports"],
                         {"value": 0.5, "angle": 135})
        self.assertEqual(hardware.set_servo("arm", -1)["ports"],
                         {"value": -1, "angle": 0})
        with self.assertRaises(ValueError):
            hardware.execute_action("arm", "set_angle", {"angle": 181})

    def test_action_via_pico(self):
        self.connect_to_pico("servo")
        reading = self.manager.execute_action("device", "set_position", {'position': 0.5})
        self.assertEqual(reading["ports"]["value"], 0.5)
