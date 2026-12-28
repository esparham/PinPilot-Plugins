from unittest.mock import Mock, call

from backend.plugins.v2 import KINDS, READ_STATE
from tests.support import driver
from tests.hardware import MockHardwareTestCase


class HardwareInterfaceTests(MockHardwareTestCase):
    def test_potentiometer_publishes_changes_outside_its_deadband(self):
        context = Mock()
        readings = [0.25, 0.253, 0.247, 0.27, 0.271]
        context.access.side_effect = [{"OUT": value} for value in readings]
        dial = driver("rotary_potentiometer").RotaryPotentiometer({"threshold": 0.5, "deadband": 0.01}, context)

        self.assertEqual([dial.run("read", {})["level"] for _ in readings], readings)
        self.assertEqual(context.publish.call_args_list, [
            call({"level": value}) for value in [0.25, 0.25, 0.25, 0.27, 0.27]
        ])

    def test_adc_potentiometer(self):
        hardware = self.manager
        hardware.add_device("register", "shift_register_74hc595", {"pins": [20, 21, 22]})
        self.addCleanup(KINDS["rotary_potentiometer"].close)
        hardware.add_device("pico", "pico_interface", {})
        hardware.add_device("adc", "mcp3008_interface", {"connection": {
            "interface_id": "pico", "terminals": {"MOSI": "GP2", "MISO": "GP3", "SCLK": "GP4", "CS": "GP5"},
        }})
        self.assertEqual(hardware.execute_action("adc", READ_STATE)["action_result"], {
            "channels": dict.fromkeys((f"CH{i}" for i in range(8)), 0.0),
        })
        self.assertEqual(hardware.pin_states("adc")["pins"], {
            f"CH{i}": {"normalized_value": 0.0} for i in range(8)
        })
        hardware.add_device("dial", "rotary_potentiometer", {"connection": {
            "interface_id": "adc", "terminals": {"OUT": "CH7"},
        }})
        self.assertEqual(hardware.execute_action("dial", "read")["ports"], {"level": 0})
        with self.assertRaisesRegex(ValueError, "analog_read"):
            hardware.add_device("invalid", "rotary_potentiometer", {"connection": {
                "interface_id": "register", "terminals": {"OUT": "Q0"},
            }})

    def test_action_via_pico(self):
        self.connect_to_pico("rotary_potentiometer", endpoints=["GP26"])
        reading = self.manager.execute_action("device", "read")
        self.assertEqual(reading["ports"]["level"], 0)
