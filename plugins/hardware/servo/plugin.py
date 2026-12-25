"""Servo with normalized position and calibrated angle controls."""
import json
from pathlib import Path

from backend.plugins.sdk import gpio_hooks

_, open_device = gpio_hooks(__file__)


def resolve(kind, options):
    low, high = sorted((options["min_angle"], options["max_angle"]))
    if low == high:
        raise ValueError("Servo angle limits must be different")
    if not 0 < options["min_pulse_width"] < options["max_pulse_width"] < 0.02:
        raise ValueError("Pulse widths must increase and be between 0 and 0.02 seconds")
    actions = json.loads(Path(__file__).with_name("plugin.json").read_text())["devices"][0]["actions"]
    angle = next(action for action in actions if action["name"] == "set_angle")
    angle["parameters"][0].update(min=low, max=high, default=(low + high) / 2)
    return {"actions": actions}
