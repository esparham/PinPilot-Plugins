"""PinPilot device plugin: Light sensor (LDR + RC)."""
from backend.plugins.sdk import gpio_hooks

resolve, open_device = gpio_hooks(__file__)
