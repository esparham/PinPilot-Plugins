"""PinPilot device plugin: Relay module."""
from backend.plugins.sdk import gpio_hooks

resolve, open_device = gpio_hooks(__file__)
