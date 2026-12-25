"""Read MPU6050 motion and die temperature over Linux I²C."""

from struct import unpack
from time import sleep

from smbus2 import SMBus

from backend.plugins.runtime.interface_drivers import InterfaceI2C


I2C_BUS = 1
WHO_AM_I = 0x75
EXPECTED_ID = 0x68
POWER_MANAGEMENT = 0x6B
SAMPLE_RATE_DIVIDER = 0x19
FILTER_CONFIG = 0x1A
GYRO_CONFIG = 0x1B
ACCEL_CONFIG = 0x1C
ACCEL_XOUT_H = 0x3B


class MPU6050:
    def __init__(self, address, context):
        self.address = address
        self.context = context
        self.bus = None
        if context.mock and not context.access:
            return

        self.bus = InterfaceI2C(context) if context.access else SMBus(I2C_BUS)
        try:
            identity = self.bus.read_byte_data(address, WHO_AM_I)
            if identity != EXPECTED_ID:
                raise ValueError(f"Expected an MPU6050 at 0x{address:02X}, got device ID 0x{identity:02X}")

            self.bus.write_byte_data(address, POWER_MANAGEMENT, 0x80)  # Reset.
            if not context.mock:
                sleep(0.1)
            self.bus.write_byte_data(address, POWER_MANAGEMENT, 0x01)  # Wake with the gyro PLL.
            self.bus.write_byte_data(address, FILTER_CONFIG, 4)  # 20 Hz gyro low-pass filter.
            self.bus.write_byte_data(address, SAMPLE_RATE_DIVIDER, 19)  # 1 kHz / (1 + 19).
            self.bus.write_byte_data(address, GYRO_CONFIG, 0x18)  # ±2000 °/s.
            self.bus.write_byte_data(address, ACCEL_CONFIG, 0)  # ±2 g.
            if not context.mock:
                sleep(0.1)
        except Exception:
            self.close()
            raise

    def run(self, operation, inputs):
        if operation != "read":
            raise ValueError(f"Unknown MPU6050 operation: {operation}")
        if self.bus is None:
            ax, ay, az, temp, gx, gy, gz = 0, 0, 16_384, -3_920, 0, 0, 0
        else:
            frame = self.bus.read_i2c_block_data(self.address, ACCEL_XOUT_H, 14)
            ax, ay, az, temp, gx, gy, gz = unpack(">7h", bytes(frame))
        reading = {
            "accel_x_g": round(ax / 16_384, 5),
            "accel_y_g": round(ay / 16_384, 5),
            "accel_z_g": round(az / 16_384, 5),
            "gyro_x_dps": round(gx / 16.4, 3),
            "gyro_y_dps": round(gy / 16.4, 3),
            "gyro_z_dps": round(gz / 16.4, 3),
            "temperature_c": round(temp / 340 + 36.53, 2),
        }
        self.context.publish(reading)
        return reading

    def close(self):
        if self.bus is not None:
            self.bus.close()


def resolve(kind, options):
    return {"resources": [{"type": "i2c", "bus": I2C_BUS, "address": options["address"]}]}


def open_device(kind, options, context):
    return MPU6050(options["address"], context)
