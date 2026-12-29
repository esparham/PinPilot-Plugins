"""PinPilot Pico handler for WS2812 and SK6812 LED frames."""

from binascii import unhexlify
import machine
import time

TIMINGS = {800000: (400, 850, 800, 450), 400000: (500, 2000, 1200, 1300)}


def handlers(context):
    def write(numbers, values):
        if len(values) != 1:
            raise ValueError("An addressable LED write needs one GPIO endpoint")
        key = next(iter(values))
        request = values[key]
        frequency, data = request["frequency"], request["data"]
        if (type(frequency) is not int or frequency not in TIMINGS or not isinstance(data, str)
                or not 2 <= len(data) <= 8192 or len(data) % 2):
            raise ValueError("Invalid addressable LED frame")
        frame = unhexlify(data)
        pin = numbers[key]
        context["prepare"](pin)
        signal = machine.Pin(pin, machine.Pin.OUT, value=0)
        machine.bitstream(signal, 0, TIMINGS[frequency], frame)
        time.sleep_us(300)
        context["record_addressable_led"](pin, frequency)

    return {"addressable_led_write": write}
