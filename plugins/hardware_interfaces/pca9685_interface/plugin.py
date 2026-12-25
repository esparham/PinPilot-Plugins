from time import sleep

from smbus2 import SMBus

MODE1 = 0x00
MODE2 = 0x01
CHANNEL_BASE = 0x06
PRESCALE = 0xFE
AUTO_INCREMENT = 0x20
SLEEP = 0x10
RESTART = 0x80
TOTEM_POLE = 0x04
FULL = 0x10


def resolve(kind, options):
    if options["address"] == 0x70:
        raise ValueError("0x70 (112) is the PCA9685 broadcast address. Select the board's individual address.")
    return {"resources": [{"type": "i2c", "bus": 1, "address": options["address"]}],
            "disabled_capabilities": [] if options["frequency"] == 50 else ["servo_write"]}


class PWMController:
    def __init__(self, options, context):
        self.context = context
        self.address = options["address"]
        self.frequency = options["frequency"]
        self.access = context.access
        self.bus = None
        self.duty_cycles = {}
        try:
            if not self.access and not context.mock:
                self.bus = SMBus(1)
            prescale = min(255, max(3, round(25_000_000 / (4096 * options["frequency"])) - 1))
            self.write(MODE1, [AUTO_INCREMENT | SLEEP])
            self.write(PRESCALE, [prescale])
            self.write(MODE2, [TOTEM_POLE])
            for channel in range(16):
                self.set_duty(channel, 0)
            self.write(MODE1, [AUTO_INCREMENT])
            sleep(0.001)
            self.write(MODE1, [AUTO_INCREMENT | RESTART])
        except Exception:
            self.close()
            raise

    def write(self, register, data):
        if self.access:
            self.access("i2c_write", {"SDA": {"address": self.address, "data": [register, *data]}, "SCL": None})
        elif self.bus is not None:
            self.bus.write_i2c_block_data(self.address, register, data)

    def set_duty(self, channel, duty):
        counts = round(duty * 4096)
        if counts == 0:
            data = [0, 0, 0, FULL]
        elif counts == 4096:
            data = [0, FULL, 0, 0]
        else:
            data = [0, 0, counts & 0xFF, counts >> 8]
        self.write(CHANNEL_BASE + channel * 4, data)
        self.duty_cycles[f"LED{channel}"] = counts / 4096

    def exchange(self, capability, values):
        if capability == "digital_write":
            if any(type(value) is not bool for value in values.values()):
                raise ValueError("Expected boolean output values")
        elif capability in {"pwm_write", "servo_write"}:
            if capability == "servo_write" and self.frequency != 50:
                raise ValueError("Set the PCA9685 frequency to 50 Hz for servos")
            if capability == "servo_write":
                values = {endpoint: 0 if duty is None else duty for endpoint, duty in values.items()}
            if any(type(value) not in (int, float) or not 0 <= value <= 1 for value in values.values()):
                raise ValueError("PWM duty must be between 0 and 1")
        else:
            raise ValueError("Unsupported PCA9685 operation")
        previous = self.duty_cycles.copy()
        for endpoint in sorted(values, key=values.get):
            self.set_duty(int(endpoint[3:]), values[endpoint])
        for endpoint in values:
            value = self.duty_cycles[endpoint]
            if value != previous[endpoint]:
                self.context.emit("channel_changed", {"pin": endpoint, "previous": previous[endpoint], "value": value})

    def read_pin_states(self):
        return {"source": "commanded", "pins": {pin: {"duty_cycle": value} for pin, value in self.duty_cycles.items()}}

    def run(self, operation, inputs):
        return {"configured_frequency_hz": self.frequency, "last_written_duty_cycles": self.duty_cycles.copy()}

    def close(self):
        if self.bus is not None:
            self.bus.close()


def open_device(kind, options, context):
    return PWMController(options, context)
