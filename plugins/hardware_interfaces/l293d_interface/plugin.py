from gpiozero import DigitalOutputDevice, PWMOutputDevice

from backend.plugins.runtime.interface_drivers import InterfaceOutput

OUTPUTS = tuple(f"OUT{i}" for i in range(1, 5))
PAIRS = (OUTPUTS[:2], OUTPUTS[2:])


class L293D:
    def __init__(self, pins, emit=None):
        self.emit = emit
        self.enables = []
        self.outputs = {}
        try:
            for pin in pins[4:]:
                self.enables.append(DigitalOutputDevice(pin, initial_value=False))
            for name, pin in zip(OUTPUTS, pins[:4]):
                self.outputs[name] = PWMOutputDevice(pin, initial_value=0)
        except Exception:
            self.close()
            raise

    def exchange(self, capability, values):
        if capability == "digital_write":
            valid = all(type(value) is bool for value in values.values())
        elif capability == "pwm_write":
            valid = all(type(value) in (bool, int, float) and 0 <= value <= 1 for value in values.values())
        else:
            valid = False
        if not valid or not values.keys() <= self.outputs.keys():
            raise ValueError("Expected digital or PWM output values")
        changes = []
        for pair, enable in zip(PAIRS, self.enables):
            if not any(name in values for name in pair):
                continue
            previous = self.direction(pair)
            # Disable the bridge during direction changes and coast when stopped.
            enable.off()
            for name in pair:
                if name in values:
                    self.outputs[name].value = float(values[name])
            if any(self.outputs[name].value for name in pair):
                enable.on()
            direction = self.direction(pair)
            if previous != direction:
                event = "motor_started" if previous == "stopped" else "motor_stopped" if direction == "stopped" else "motor_direction_changed"
                changes.append((event, {"bridge": f"{pair[0]}-{pair[1]}", "direction": direction}))
        if self.emit:
            for event, payload in changes:
                self.emit(event, payload)

    def direction(self, pair):
        forward, backward = (self.outputs[name].value for name in pair)
        if forward == backward:
            return "stopped"
        return "forward" if forward > backward else "backward"

    def read_pin_states(self):
        pins = {}
        for pair, enable, name in zip(PAIRS, self.enables, ("EN12", "EN34")):
            enabled = bool(enable.value)
            pins[name] = {"level": enabled}
            for output in pair:
                duty = {"duty_cycle": float(self.outputs[output].value)}
                pins[f"IN{output[3:]}"] = duty
                pins[output] = duty if enabled else {"high_impedance": True}
        return {"source": "commanded", "pins": pins}

    def run(self, operation, inputs):
        return {"outputs": {name: float(line.value) for name, line in self.outputs.items()},
                "enables": {name: bool(line.value) for name, line in zip(("EN12", "EN34"), self.enables)}}

    def close(self):
        for line in self.enables:
            line.off()
            line.close()
        for line in self.outputs.values():
            line.off()
            line.close()


def open_device(kind, options, context):
    if kind == "dc_motor":
        if not context.access:
            raise ValueError("Connect this motor through a compatible H-bridge hardware interface")
        return InterfaceOutput("motor", options, context)
    return L293D(context.pins, context.emit)
