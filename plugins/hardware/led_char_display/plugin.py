"""PinPilot device plugin: Seven-segment character display."""
from backend.plugins.sdk import gpio_hooks

resolve, open_device = gpio_hooks(__file__)


open_local = open_device


def open_device(kind, options, context):
    if not context.access:
        return open_local(kind, options, context)
    return InterfaceDisplay(options, context)


class InterfaceDisplay:
    def __init__(self, options, context):
        from gpiozero.fonts import load_font_7seg
        from importlib.resources import files

        self.context = context
        self.active_high = options["active_high"]
        with files("gpiozero.fonts").joinpath("7seg.txt").open() as source:
            self.font = load_font_7seg(source)

    def run(self, operation, inputs):
        text = inputs["text"].upper()
        if len(text) != 1 or text not in self.font:
            raise ValueError("Select one supported seven-segment character")
        segments = self.font[text]
        values = {terminal: bool(lit) == self.active_high for terminal, lit in
                  zip(self.context.terminals, (*segments, 0))}
        self.context.access("digital_write", values)
        # GPIO Zero uses the first glyph for aliases with identical segment patterns.
        displayed = next(char for char, pattern in self.font.items() if pattern == segments)
        self.context.publish({"value": displayed})
