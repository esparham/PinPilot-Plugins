"""Decode an active-low NEC receiver using GPIO edge timestamps."""

from threading import Lock

from gpiozero import InputDevice

from backend.plugins.runtime.gpiozero_factory import release_gpio_pins
from backend.plugins.runtime.interface_drivers import EdgeStream


class InfraredReceiver:
    def __init__(self, context):
        self.context = context
        self.last_edge = None
        self.mark = 0.0
        self.bit_count = None
        self.code = 0
        self.lock = Lock()
        self.closed = False
        self.input = None
        self.stream = EdgeStream(context, "up") if context.access else None
        context.publish({"code": None})
        if self.stream:
            return
        try:
            self.input = InputDevice(context.pins[0], pull_up=True)
            self.input.pin.bounce = None
            self.input.pin.edges = "both"
            self.input.pin.when_changed = self.edge
        except Exception:
            self.close()
            raise

    def edge(self, ticks, level):
        with self.lock:
            if self.closed:
                return

            previous, self.last_edge = self.last_edge, ticks
            if previous is None:
                return
            if self.stream:
                duration = ((ticks - previous) % (1 << 30)) / 1_000_000
            else:
                duration = self.input.pin_factory.ticks_diff(ticks, previous)
            if level:
                self.mark = duration
                return

            # A falling edge completes the preceding low mark and high space.
            mark, self.mark = self.mark, 0.0
            if 0.007 <= mark <= 0.011 and 0.0033 <= duration <= 0.0057:
                self.bit_count = 0
                self.code = 0
                return
            if self.bit_count is None:
                return

            zero = 0.00025 <= duration <= 0.0008
            one = 0.0011 <= duration <= 0.0022
            if not (0.00025 <= mark <= 0.0009 and (zero or one)):
                self.bit_count = None
                return

            # Preserve the Pico library's wire order and hex formatting.
            self.code = (self.code << 1) | one
            self.bit_count += 1
            if self.bit_count == 32:
                self.bit_count = None
                reading = {"code": hex(self.code)}
                self.context.publish(reading)
                self.context.emit("button_pressed", reading)

    def run(self, operation, parameters):
        _, edges, reset = self.stream.read()
        if reset:
            self.last_edge, self.mark, self.bit_count = None, 0.0, None
        for _, _, tick, level in edges:
            self.edge(tick, level)

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.closed = True
        try:
            if self.input is not None:
                try:
                    self.input.pin.when_changed = None
                finally:
                    self.input.close()
        finally:
            release_gpio_pins(self.context.pins)


def open_device(kind, options, context):
    return InfraredReceiver(context)
