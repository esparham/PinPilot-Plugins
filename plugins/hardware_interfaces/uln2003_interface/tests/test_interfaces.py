from unittest.mock import Mock, call

from backend.plugins.v2 import KINDS, READ_STATE
from tests.hardware import MockHardwareTestCase


class HardwareInterfaceTests(MockHardwareTestCase):
    def test_uln2003_controls_a_connected_stepper(self):
        hardware = self.manager
        for kind in ("uln2003_interface", "unipolar_stepper"):
            self.addCleanup(KINDS[kind].close)
        events = Mock()
        hardware.add_device("coils", "uln2003_interface", {"pins": [18, 19, 20, 21]},
                            on_event=lambda name: lambda payload=None, **_: events(name, payload))
        hardware.add_device("stepper", "unipolar_stepper", {"options": {"hold": True}, "connection": {
            "interface_id": "coils", "terminals": {f"COIL{i}": f"OUT{i}" for i in range(1, 5)},
        }})
        self.assertEqual(hardware.execute_action("stepper", "move", {"steps": 2})["ports"], {"position": 2})
        self.assertEqual(hardware.execute_action("coils", READ_STATE)["action_result"]["outputs"], {
            "OUT1": False, "OUT2": True, "OUT3": False, "OUT4": False,
        })
        pins = hardware.pin_states("coils")["pins"]
        self.assertEqual(pins["OUT2"], {"active": True})
        self.assertEqual(pins["OUT3"], {"active": False})
        self.assertEqual(pins["IN2"], {"level": True})
        self.assertEqual(hardware.execute_action("stepper", "move", {"steps": -1})["ports"], {"position": 1})
        self.assertEqual(events.call_args_list, [
            call("movement_completed", {"steps": 2, "position": 2}),
            call("movement_completed", {"steps": -1, "position": 1}),
        ])
        hardware.execute_action("stepper", "release")
        self.assertEqual(hardware.execute_action("coils", READ_STATE)["action_result"]["outputs"], {
            f"OUT{i}": False for i in range(1, 5)
        })
