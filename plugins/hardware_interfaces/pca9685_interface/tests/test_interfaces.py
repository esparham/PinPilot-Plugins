from unittest.mock import Mock, call, patch

from backend.plugins.v2 import KINDS, READ_STATE
from tests.support import driver
from tests.hardware import MockHardwareTestCase


class HardwareInterfaceTests(MockHardwareTestCase):
    def test_pca9685_uses_pwm_channels_with_existing_led_actions(self):
        hardware = self.manager
        hardware.add_device("pico", "pico_interface", {})
        hardware.add_device("i2c_pwm", "pca9685_interface", {})
        hardware.add_device("remote_pwm", "pca9685_interface", {"connection": {
            "interface_id": "pico", "terminals": {"SDA": "GP0", "SCL": "GP1"},
        }})
        for led, parent in (("desk", "i2c_pwm"), ("remote", "remote_pwm")):
            duty_cycles = dict.fromkeys((f"LED{i}" for i in range(16)), 0.0)
            self.assertEqual(hardware.execute_action(parent, READ_STATE)["action_result"], {
                "configured_frequency_hz": 200, "last_written_duty_cycles": duty_cycles,
            })
            hardware.add_device(led, "led", {"connection": {
                "interface_id": parent, "terminals": {"SIGNAL": "LED2"},
            }, "options": {"initial_value": 0.25}})
            self.assertEqual(hardware.describe(led)["ports"], {"value": 0.25})
            self.assertEqual([control["type"] for control in hardware.definition(led).controls], ["toggle", "range"])
            self.assertEqual(hardware.execute_action(led, "set_brightness", {"brightness": 0.5})["ports"], {"value": 0.5})
            hardware.execute_action(led, "off")
            self.assertEqual(hardware.execute_action(led, "on")["ports"], {"value": 0.5})
            duty_cycles["LED2"] = 0.5
            self.assertEqual(hardware.execute_action(parent, READ_STATE)["action_result"]["last_written_duty_cycles"],
                             duty_cycles)
            snapshot = hardware.pin_states(parent)
            self.assertEqual(snapshot["source"], "commanded")
            self.assertEqual(snapshot["pins"], {name: {"duty_cycle": value} for name, value in duty_cycles.items()})

    def test_pca9685_servo_requires_50_hz(self):
        hardware = self.manager
        self.addCleanup(KINDS["servo"].close)
        hardware.add_device("pwm", "pca9685_interface", {})
        config = {"connection": {"interface_id": "pwm", "terminals": {"SIGNAL": "LED0"}}}
        with self.assertRaisesRegex(ValueError, "servo_write"):
            hardware.add_device("servo", "servo", config)
        hardware.add_device("pwm", "pca9685_interface", {"options": {"frequency": 50}})
        hardware.add_device("servo", "servo", config)
        self.assertEqual(hardware.execute_action("servo", "servo_max")["ports"], {"value": 1, "angle": 90})
        self.assertEqual(hardware.execute_action("servo", "set_angle", {"angle": -45})["ports"],
                         {"value": -0.5, "angle": -45})

    def test_pca9685_writes_only_the_addressed_channel(self):
        plugin = driver("pca9685_interface")
        from backend.plugins.sdk import Context

        with self.assertRaisesRegex(ValueError, "broadcast address"):
            plugin.resolve("pca9685_interface", {"address": 0x70})
        with patch.object(plugin, "SMBus") as bus:
            context = Context("pwm", [], [], False, Mock(), Mock())
            controller = plugin.open_device("pca9685_interface", {"address": 64, "frequency": 200}, context)
        self.addCleanup(controller.close)
        writes = bus.return_value.write_i2c_block_data
        writes.assert_any_call(64, 0xFE, [30])
        writes.reset_mock()
        controller.exchange("pwm_write", {"LED3": 0.5, "LED8": 1})
        controller.exchange("digital_write", {"LED3": False})
        self.assertEqual(writes.call_args_list, [
            call(64, 0x12, [0, 0, 0, 8]),
            call(64, 0x26, [0, 16, 0, 0]),
            call(64, 0x12, [0, 0, 0, 16]),
        ])
        writes.side_effect = OSError("I2C write failed")
        with self.assertRaises(OSError):
            controller.exchange("pwm_write", {"LED8": 0.75})
        self.assertEqual(controller.run(READ_STATE, {})["last_written_duty_cycles"]["LED8"], 1.0)
        self.assertEqual(context.emit.call_args_list, [
            call("channel_changed", {"pin": "LED3", "previous": 0.0, "value": 0.5}),
            call("channel_changed", {"pin": "LED8", "previous": 0.0, "value": 1.0}),
            call("channel_changed", {"pin": "LED3", "previous": 0.5, "value": 0.0}),
        ])
