from backend.runtime import service as main

from tests.api import MockApiTestCase


class PluginTests(MockApiTestCase):
    def test_i2c_register_actions_and_address_claims(self):
        bus = self.device("i2c_custom", pins=[2, 3], options={"address": 32})
        second = self.device("i2c_custom", name="Second I2C device", pins=[2, 3], options={"address": 33})
        self.assertEqual(main.manager.describe(bus)["shared_i2c_pins"], [2, 3])
        duplicate = self.client.post("/api/devices", json={
            "name": "Duplicate address", "kind": "i2c_custom", "pins": [2, 3], "options": {"address": 32},
        })
        self.assertIn("Resource conflict", duplicate.json()["detail"])
        self.request("POST", f"devices/{bus}/transaction", json={"operation": "write", "register": 1, "value": 42})
        self.assertEqual(self.action(bus, "read_register", register=1)["action_result"], {"data": [42]})
        self.assertEqual(self.action(second, "read_register", register=1)["action_result"], {"data": [0]})
