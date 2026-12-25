import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from plugins.hardware.dht22.plugin import open_device as open_dht


class DHTTests(unittest.TestCase):
    def test_selected_model_reads_bcm_pin_and_releases_driver(self):
        pin = object()
        for model in ("DHT11", "DHT22"):
            sensor = Mock(temperature=21.5, humidity=48.0)
            drivers = SimpleNamespace(DHT11=Mock(return_value=sensor), DHT22=Mock(return_value=sensor))
            context = Mock(mock=False, pins=[22], access=None)
            with self.subTest(model=model), patch.dict("sys.modules", {
                "adafruit_dht": drivers,
                "board": SimpleNamespace(D22=pin),
            }):
                device = open_dht("dht22", {"model": model}, context)
                getattr(drivers, model).assert_called_once_with(pin, use_pulseio=False)
                reading = {"temperature_c": 21.5, "humidity_percent": 48.0}
                self.assertEqual(device.run("read", {}), reading)
                context.publish.assert_called_once_with(reading)
                context.publish_status.assert_called_once_with({"value": reading})
                device.close()
                sensor.exit.assert_called_once_with()
