from backend.plugins.runtime.gpiozero_factory import create_driver
from gpiozero import Device
from gpiozero.pins.mock import MockFactory
from unittest.mock import patch

import unittest


class PluginTests(unittest.TestCase):
    def test_driver_applies_debounce_to_both_pins(self) -> None:
        with patch.object(Device, "pin_factory", MockFactory()):
            with create_driver("rotary_encoder", [17, 18], {"bounce_time": 0.02}, None) as encoder:
                self.assertEqual(encoder.a.pin.bounce, 0.02)
                self.assertEqual(encoder.b.pin.bounce, 0.02)
