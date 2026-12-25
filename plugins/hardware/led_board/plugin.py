"""PinPilot device plugin: LEDBoard (5 LEDs)."""
from backend.plugins.core import gpio_identifiers as ids
from backend.plugins.sdk import gpio_hooks

resolve, open_device = gpio_hooks(__file__)
