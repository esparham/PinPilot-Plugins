from unittest.mock import Mock, call

from backend.plugins.v2 import KINDS, READ_STATE
from tests.hardware import MockHardwareTestCase


class HardwareInterfaceTests(MockHardwareTestCase):
    def test_l293d_controls_connected_motors(self):
        hardware = self.manager
        for kind in ("l293d_interface", "dc_motor"):
            self.addCleanup(KINDS[kind].close)
        events = Mock()
        hardware.add_device("bridge", "l293d_interface", {"pins": [5, 6, 12, 13, 16, 17]},
                            on_event=lambda name: lambda payload=None, **_: events(name, payload))
        with self.assertRaisesRegex(ValueError, "compatible H-bridge hardware interface"):
            hardware.add_device("direct", "dc_motor", {})
        for motor, pair in (("left", ("OUT1", "OUT2")), ("right", ("OUT3", "OUT4"))):
            hardware.add_device(motor, "dc_motor", {"connection": {"interface_id": "bridge", "terminals": {
                "FORWARD": pair[0], "BACKWARD": pair[1],
            }}})
        hardware.execute_action("left", "forward")
        hardware.execute_action("right", "backward")
        self.assertEqual(hardware.execute_action("bridge", READ_STATE)["action_result"]["outputs"], {
            "OUT1": 1, "OUT2": 0, "OUT3": 0, "OUT4": 1,
        })
        snapshot = hardware.pin_states("bridge")
        self.assertEqual(snapshot["source"], "commanded")
        self.assertEqual(snapshot["pins"]["EN12"], {"level": True})
        self.assertEqual(snapshot["pins"]["OUT1"], {"duty_cycle": 1.0})
        hardware.execute_action("left", "reverse")
        hardware.execute_action("right", "stop")
        self.assertEqual(hardware.execute_action("bridge", READ_STATE)["action_result"]["outputs"], {
            "OUT1": 0, "OUT2": 1, "OUT3": 0, "OUT4": 0,
        })
        self.assertEqual(events.call_args_list, [
            call("motor_started", {"bridge": "OUT1-OUT2", "direction": "forward"}),
            call("motor_started", {"bridge": "OUT3-OUT4", "direction": "backward"}),
            call("motor_direction_changed", {"bridge": "OUT1-OUT2", "direction": "backward"}),
            call("motor_stopped", {"bridge": "OUT3-OUT4", "direction": "stopped"}),
        ])
        pins = hardware.pin_states("bridge")["pins"]
        self.assertEqual(pins["EN34"], {"level": False})
        self.assertEqual(pins["OUT3"], {"high_impedance": True})
        self.assertEqual(pins["OUT2"], {"duty_cycle": 1.0})
