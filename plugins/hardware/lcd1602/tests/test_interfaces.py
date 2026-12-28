from unittest.mock import Mock, patch

from backend.plugins.v2 import KINDS
from tests.support import driver
from tests.hardware import MockHardwareTestCase


class HardwareInterfaceTests(MockHardwareTestCase):
    def test_lcd1602_uses_configured_linux_i2c_bus_and_pins(self):
        kind = "lcd1602_pcf8574"
        lcd1602 = driver(kind)
        self.addCleanup(KINDS[kind].close)
        default = self.manager.add_device("default-lcd", kind, {})
        self.assertEqual(default["shared_i2c_pins"], [2, 3])
        options = {"bus": 3, "sda_gpio": 4, "scl_gpio": 5, "address": 39}
        custom = self.manager.add_device("other-lcd", kind, {"options": options})
        self.assertEqual(custom["shared_i2c_pins"], [4, 5])
        with self.assertRaisesRegex(ValueError, "reserved"):
            self.manager.allocate_pins("digital", [4])
        with self.assertRaisesRegex(ValueError, "distinct SDA and SCL"):
            self.manager.add_device("missing-pins", kind, {"options": {"bus": 4}})
        with self.assertRaisesRegex(ValueError, "distinct SDA and SCL"):
            self.manager.add_device("duplicate-pins", kind, {"options": {"bus": 4, "sda_gpio": 6, "scl_gpio": 6}})
        with patch("smbus2.SMBus") as open_bus, patch.object(lcd1602, "LCD1602"):
            lcd1602.open_device(kind, options, Mock(access=None, mock=False))
            open_bus.assert_called_once_with(3)

    def test_action_via_pico(self):
        self.connect_to_pico("lcd1602_pcf8574")
        self.manager.execute_action("device", "read_state")
