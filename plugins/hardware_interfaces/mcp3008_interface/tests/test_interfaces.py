from unittest.mock import Mock, call, patch
import tempfile
from pathlib import Path

from backend.plugins.v2 import READ_STATE
from tests.hardware import MockHardwareTestCase
from tests.support import driver


class HardwareInterfaceTests(MockHardwareTestCase):
    def test_analog_interface_ports_support_independent_workflow_thresholds(self):
        from fastapi import BackgroundTasks
        from backend.automation.models import Draft, Publish
        from backend.automation.timed_triggers import TimedTriggers
        from backend.automation.workflows import Workflows
        from backend.storage.db import initialize_database

        hardware = self.manager
        hardware.add_device("adc", "mcp3008_interface", {})
        sample = hardware.execute_action("adc", "sample_channels")
        self.assertEqual(set(sample["ports"]), {f"CH{i}" for i in range(8)})
        self.assertTrue(all(0 <= value <= 1 for value in sample["ports"].values()))
        hardware.add_device("pico", "pico_interface", {"options": {"monitor_analog": ["GP26", "GP28"]}})
        pico = hardware.execute_action("pico", "check_connection")
        self.assertEqual(pico["ports"], {"GP26": 0.0, "GP28": 0.0})
        self.assertEqual({field["name"] for field in pico["configured_outputs"]}, {"GP26", "GP28"})
        with self.assertRaisesRegex(ValueError, "distinct"):
            hardware.add_device("other", "pico_interface", {"options": {"monitor_analog": ["GP26", "GP26"]}})

        workflows = Workflows(hardware.definition, None, Mock())
        with tempfile.TemporaryDirectory() as directory, patch.dict(
            "os.environ", {"PINPILOT_DB_PATH": str(Path(directory) / "test.db")},
        ):
            initialize_database()

            def threshold(device, port, value, reset, seconds=0, cadence=1):
                draft = Draft.model_validate({"name": f"{device} {port} above {value}", "steps": [
                    {"id": "start", "kind": "trigger", "device_id": device, "capability": "__threshold",
                     "inputs": {"port": port, "direction": "above", "value": value, "reset": reset,
                                "seconds": seconds, "sample_seconds": cadence}},
                    {"id": "finish", "kind": "fields", "after": "start", "inputs": {"matched": True}},
                ]})
                ident = workflows.create(draft)["id"]
                workflows.publish(ident, Publish(revision=1), BackgroundTasks())
                return ident

            low = threshold("adc", "CH0", 0.2, 0.1)
            high = threshold("adc", "CH0", 0.7, 0.6, seconds=2, cadence=3)
            remote = threshold("pico", "GP28", 0.4, 0.3)
            triggers = TimedTriggers()
            self.assertEqual(triggers.measurement_devices()[0], {"adc": 1, "pico": 1})

            def readings(at, value, remote_value=0):
                adc_state = {**sample, "reading_at": at, "ports": {**sample["ports"], "CH0": value}}
                pico_state = {**pico, "reading_at": at, "ports": {**pico["ports"], "GP28": remote_value}}
                return {row["id"]: payload for row, payload in triggers.sensor_events([adc_state, pico_state], at)}

            self.assertEqual(set(readings(1, 0.3)), {low})
            self.assertEqual(readings(2, 0.8), {})
            self.assertEqual(set(readings(3, 0.8, 0.5)), {remote})
            self.assertEqual(set(readings(4, 0.8, 0.5)), {high})
            self.assertEqual(readings(5, 0.05, 0.2), {})
            self.assertEqual(set(readings(6, 0.3, 0.5)), {low, remote})

    def test_adc_channels_and_provider_compatibility(self):
        hardware = self.manager
        hardware.add_device("adc", "mcp3008_interface", {})
        hardware.add_device("pico", "pico_interface", {})
        channels = hardware.execute_action("adc", READ_STATE)["action_result"]["channels"]
        self.assertEqual(set(channels), {f"CH{i}" for i in range(8)})
        for level in channels.values():
            self.assertAlmostEqual(level, 0.0, places=3)
        snapshot = hardware.pin_states("adc")
        self.assertEqual(snapshot["source"], "measured")
        self.assertEqual(snapshot["pins"], {name: {"normalized_value": value} for name, value in channels.items()})
        for ident, parent, endpoint in (("one", "adc", "CH0"), ("two", "adc", "CH1"), ("three", "pico", "GP26")):
            hardware.add_device(ident, "analog_input", {"connection": {
                "interface_id": parent, "terminals": {"OUT": endpoint},
            }})
            level = hardware.execute_action(ident, "read")["action_result"]["level"]
            self.assertGreaterEqual(level, 0)
            self.assertLessEqual(level, 1)
        with self.assertRaisesRegex(ValueError, "analog_read"):
            hardware.add_device("invalid", "analog_input", {"connection": {
                "interface_id": "pico", "terminals": {"OUT": "GP0"},
            }})

    def test_converter_emits_events_only_when_readings_cross_the_threshold(self):
        Converter = driver("mcp3008_interface").Converter
        context = Mock(access=None, mock=True)
        adc = Converter(0, context, 0.5)
        with patch.object(adc, "exchange", side_effect=[{"CH0": 0.2}, {"CH0": 0.8}, {"CH0": 0.9}, {"CH0": 0.1}]):
            for _ in range(4):
                adc.run("sample_channels", {})
        self.assertEqual(context.emit.call_args_list, [
            call("above_threshold", {"pin": "CH0", "value": 0.8, "threshold": 0.5}),
            call("below_threshold", {"pin": "CH0", "value": 0.1, "threshold": 0.5}),
        ])
