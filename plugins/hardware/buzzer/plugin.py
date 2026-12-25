"""PinPilot device plugin: Buzzer."""
from backend.plugins.sdk import gpio_hooks

resolve, open_device = gpio_hooks(__file__)
