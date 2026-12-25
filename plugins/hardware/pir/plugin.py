"""PinPilot device plugin: PIR motion sensor."""
from backend.plugins.sdk import gpio_hooks

resolve, open_device = gpio_hooks(__file__)
