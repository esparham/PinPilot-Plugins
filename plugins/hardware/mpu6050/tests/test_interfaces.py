from tests.hardware import MockHardwareTestCase


class HardwareInterfaceTests(MockHardwareTestCase):
    def test_action_via_pico(self):
        self.connect_to_pico("mpu6050")
        reading = self.manager.execute_action("device", "read")
        self.assertEqual(reading["ports"]["accel_z_g"], 1)
