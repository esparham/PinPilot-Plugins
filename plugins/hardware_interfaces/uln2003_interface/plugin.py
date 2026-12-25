from contextlib import suppress
from time import sleep

from gpiozero import DigitalOutputDevice

OUTPUTS = tuple(f"OUT{i}" for i in range(1, 5))
COILS = tuple(f"COIL{i}" for i in range(1, 5))
HALF_STEPS = (1, 3, 2, 6, 4, 12, 8, 9)


class ULN2003:
    def __init__(self, pins):
        self.lines = {}
        try:
            for endpoint, pin in zip(OUTPUTS, pins):
                self.lines[endpoint] = DigitalOutputDevice(pin, initial_value=False)
        except Exception:
            self.close()
            raise

    def exchange(self, capability, values):
        if capability != "digital_write" or any(
            name not in self.lines or type(value) is not bool for name, value in values.items()
        ):
            raise ValueError("Expected boolean coil output values")
        # Release outgoing coils before energizing incoming coils.
        for name, value in sorted(values.items(), key=lambda item: item[1]):
            self.lines[name].value = value

    def read_pin_states(self):
        pins = {}
        for output, line in self.lines.items():
            value = bool(line.value)
            pins[output] = {"active": value}
            pins[f"IN{output[3:]}"] = {"level": value}
        return {"source": "commanded", "pins": pins}

    def run(self, operation, inputs):
        return {"outputs": {name: bool(line.value) for name, line in self.lines.items()}}

    def close(self):
        for line in self.lines.values():
            line.off()
            line.close()


class Stepper:
    def __init__(self, options, context):
        if not context.access:
            raise ValueError("Connect this stepper through a compatible four-coil motor driver")
        self.context = context
        self.delay = options["step_delay_ms"] / 1000
        self.hold = options["hold"]
        self.position = 0
        self.release()
        context.publish({"position": self.position})

    def release(self):
        self.context.access("digital_write", dict.fromkeys(COILS, False))

    def run(self, operation, inputs):
        if operation == "release":
            self.release()
            return
        if operation != "move":
            raise ValueError(f"Unsupported stepper action: {operation}")
        steps = inputs["steps"]
        direction = 1 if steps > 0 else -1
        try:
            for _ in range(abs(steps)):
                position = self.position + direction
                phase = HALF_STEPS[position % len(HALF_STEPS)]
                self.context.access("digital_write", {name: bool(phase & (1 << i)) for i, name in enumerate(COILS)})
                self.position = position
                if not self.context.mock:
                    sleep(self.delay)
        except Exception:
            with suppress(ValueError, RuntimeError):
                self.release()
            raise
        if not self.hold:
            self.release()
        self.context.publish({"position": self.position})

    def close(self):
        with suppress(ValueError, RuntimeError):
            self.release()


def open_device(kind, options, context):
    if kind == "unipolar_stepper":
        return Stepper(options, context)
    return ULN2003(context.pins)
