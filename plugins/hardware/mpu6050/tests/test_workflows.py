from backend.runtime import service as main
from tests.api import MockApiTestCase


class PluginWorkflowTests(MockApiTestCase):
    def test_mpu6050_publishes_mock_readings_and_shares_i2c_pins_by_address(self):
        device = self.device("mpu6050", pins=[2, 3])
        self.device("i2c_custom", pins=[2, 3], options={"address": 0x69})
        duplicate = self.client.post("/api/devices", json={
            "name": "Duplicate address", "kind": "i2c_custom", "pins": [2, 3], "options": {"address": 0x68},
        })
        self.assertIn("Resource conflict", duplicate.json()["detail"])

        self.wait_for(lambda: main.manager.describe(device)["ports"].get("accel_z_g") == 1.0)
        state = self.action(device, "read")
        self.assertEqual(state["shared_i2c_pins"], [2, 3])
        self.assertEqual(state["ports"], state["action_result"])
        self.assertEqual(state["ports"], {
            "accel_x_g": 0.0, "accel_y_g": 0.0, "accel_z_g": 1.0,
            "gyro_x_dps": 0.0, "gyro_y_dps": 0.0, "gyro_z_dps": 0.0, "temperature_c": 25.0,
        })

    def test_mpu6050_completed_read_sends_zero_acceleration_to_result_viewer(self):
        sensor = self.device("mpu6050", pins=[2, 3])
        viewer = self.device("result_viewer")
        self.publish_workflow(sensor, "completed_read", viewer, "show_result", {
            "value": self.event_value("accel_x_g"),
        })

        self.action(sensor, "read")

        self.wait_for(lambda: main.manager.describe(viewer)["ports"].get("value") == 0.0)
