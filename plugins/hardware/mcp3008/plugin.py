"""PinPilot device plugin: Analog input (MCP3008)."""
from backend.plugins.sdk import gpio_hooks

resolve, open_device = gpio_hooks(__file__)
