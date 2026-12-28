import unittest
from queue import Queue

from backend.devices.hardware import HardwareManager
from backend.plugins import device_catalog


class MotionSensorTests(unittest.TestCase):
    def test_pir_reports_motion_and_clear(self) -> None:
        definition = next(device for device in device_catalog() if device["kind"] == "pir")
        self.assertEqual(definition["name"], {"en": "Motion sensor (PIR)", "de": "Bewegungsmelder (PIR)"})
        events = Queue()

        def on_event(name):
            def receive(payload, **_context):
                if name in {"motion", "clear"}:
                    events.put((name, payload))
            return receive

        manager = HardwareManager(mode="mock")
        self.addCleanup(manager.close)
        initial = manager.add_device("pir", "pir", {"pins": [4]}, on_event=on_event)
        self.assertIs(initial["value"], False)
        for active, event in ((True, "motion"), (False, "clear")):
            manager.simulate_button("pir", active)
            self.assertEqual(events.get(timeout=3), (event, {"value": active}))
            self.assertIs(manager.describe("pir")["value"], active)
