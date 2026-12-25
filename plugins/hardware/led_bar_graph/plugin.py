"""PinPilot device plugin: LED bar graph (5 LEDs)."""
from backend.plugins.sdk import gpio_hooks

resolve, open_device = gpio_hooks(__file__)
