from backend.runtime import service as main
from tests.api import MockApiTestCase


class PluginWorkflowTests(MockApiTestCase):
    def test_device_status_can_select_multiple_outputs_in_display_order(self):
        device_id = self.device("dht22", pin=22)
        device = self.action(device_id, "read")
        status = device["definition"]["status"]
        names = [entry["output"] for entry in status["outputs"]]
        self.assertEqual(names, ["temperature_c", "humidity_percent"])
        self.assertEqual([device["ports"][name] for name in names], [22.0, 50.0])

    def test_official_sensors(self):
        sensor = self.device("dht22", pins=[22])
        self.wait_for(lambda: main.manager.describe(sensor)["ports"].get("temperature_c") == 22.0)
        dht11 = self.device("dht22", name="DHT11", pins=[23], options={"model": "DHT11"})
        for device_id in (sensor, dht11):
            reading = self.action(device_id, "read")
            self.assertEqual(reading["action_result"], {"temperature_c": 22.0, "humidity_percent": 50.0})
        devices = {device["id"]: device for device in self.request("GET", "devices")}
        self.assertEqual(devices[dht11]["options"]["model"], "DHT11")
