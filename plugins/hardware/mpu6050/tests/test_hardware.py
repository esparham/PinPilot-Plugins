import unittest
from struct import pack
from unittest.mock import Mock, call, patch

from tests.support import driver


class MPU6050Tests(unittest.TestCase):
    @patch("time.sleep")
    @patch("smbus2.SMBus")
    def test_reads_signed_axes_at_alternate_address_and_closes_bus(self, open_bus, _sleep):
        context = Mock(mock=False, access=None)
        bus = open_bus.return_value
        bus.read_byte_data.return_value = 0x68
        bus.read_i2c_block_data.return_value = list(pack(">7h", -16_384, 8_192, 16_384, -3_400, -164, 82, 328))

        device = driver("mpu6050").MPU6050(0x69, context)
        open_bus.assert_called_once_with(1)
        bus.read_byte_data.assert_called_once_with(0x69, 0x75)
        self.assertEqual(bus.write_byte_data.call_args_list, [
            call(0x69, 0x6B, 0x80), call(0x69, 0x6B, 0x01), call(0x69, 0x1A, 4),
            call(0x69, 0x19, 19), call(0x69, 0x1B, 0x18), call(0x69, 0x1C, 0),
        ])
        reading = {
            "accel_x_g": -1.0, "accel_y_g": 0.5, "accel_z_g": 1.0,
            "gyro_x_dps": -10.0, "gyro_y_dps": 5.0, "gyro_z_dps": 20.0, "temperature_c": 26.53,
        }
        self.assertEqual(device.run("read", {}), reading)
        bus.read_i2c_block_data.assert_called_once_with(0x69, 0x3B, 14)
        context.publish.assert_called_once_with(reading)
        device.close()
        bus.close.assert_called_once_with()

    @patch("smbus2.SMBus")
    def test_closes_bus_without_configuring_an_unrecognized_chip(self, open_bus):
        bus = open_bus.return_value
        bus.read_byte_data.return_value = 0x70
        with self.assertRaisesRegex(ValueError, "got device ID 0x70"):
            driver("mpu6050").MPU6050(0x68, Mock(mock=False, access=None))
        bus.write_byte_data.assert_not_called()
        bus.close.assert_called_once_with()
