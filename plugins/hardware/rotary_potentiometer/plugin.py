"""Read a rotary potentiometer through a configured ADC channel."""


class RotaryPotentiometer:
    def __init__(self, options, context):
        if context.access is None:
            raise ValueError("Connect the potentiometer through an analog hardware interface")
        self.context = context
        self.threshold = options["threshold"]
        self.deadband = options["deadband"]
        self.published_level = None
        self.above = None

    def run(self, operation, inputs):
        if operation != "read":
            raise ValueError(f"Unknown rotary potentiometer operation: {operation}")
        try:
            level = self.context.access("analog_read", {"OUT": None})["OUT"]
        except (ValueError, RuntimeError):
            self.above = None
            raise

        state = {"level": level}
        if (self.published_level is None or level in (0, 1)
                or abs(level - self.published_level) >= self.deadband):
            self.published_level = level
        self.context.publish({"level": self.published_level})
        above = level >= self.threshold
        if self.above is not None and above != self.above:
            self.context.emit("above" if above else "below", state)
        self.above = above
        return state


def open_device(kind, options, context):
    return RotaryPotentiometer(options, context)
