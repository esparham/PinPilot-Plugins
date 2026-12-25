from gpiozero import MCP3008

from backend.plugins.runtime.interface_drivers import InterfaceSPI


def resolve(kind, options):
    return {"resources": [{"type": "spi", "bus": 0, "chip_select": options["chip_select"]}]}


class Converter:
    def __init__(self, chip_select, context, threshold=0.5):
        self.context = context
        self.threshold = threshold
        self.above = {}
        self.chip_select = chip_select
        self.channels = {}
        self.spi = InterfaceSPI(context) if context.access else None

    def exchange(self, capability, values):
        if capability != "analog_read":
            raise ValueError("Expected analog read")
        if self.spi:
            return {endpoint: self.spi.adc(int(endpoint[2:])) for endpoint in values}
        readings = {}
        for endpoint in values:
            if endpoint not in self.channels:
                self.channels[endpoint] = MCP3008(channel=int(endpoint[2:]), port=0, device=self.chip_select)
            readings[endpoint] = self.channels[endpoint].value
        return readings

    def read_pin_states(self):
        values = self.exchange("analog_read", dict.fromkeys(f"CH{i}" for i in range(8)))
        return {"source": "measured", "pins": {pin: {"normalized_value": value} for pin, value in values.items()}}

    def run(self, operation, inputs):
        try:
            readings = self.exchange("analog_read", dict.fromkeys(f"CH{i}" for i in range(8)))
        except (ValueError, RuntimeError, OSError):
            self.above.clear()
            raise
        if operation != "sample_channels":
            return {"channels": readings}
        self.context.publish(readings)
        for pin, value in readings.items():
            above = value >= self.threshold
            if pin in self.above and self.above[pin] != above:
                self.context.emit("above_threshold" if above else "below_threshold", {"pin": pin, "value": value, "threshold": self.threshold})
            self.above[pin] = above
        return {"channels": readings}

    def close(self):
        for channel in self.channels.values():
            channel.close()


def open_device(kind, options, context):
    return Converter(options["chip_select"], context, options.get("threshold", 0.5))
