from backend.devices.board import validate_pin_use
from backend.devices.hardware import HardwareManager
from backend.plugins.base import PinRole
from backend.plugins.runtime.gpiozero_factory import create_driver
from gpiozero import Device
from gpiozero.pins.mock import MockFactory
from gpiozero.pins.mock import MockPWMPin
from unittest.mock import patch

import unittest


class PluginTests(unittest.TestCase):
    def test_led_uses_software_pwm_on_gpio2(self) -> None:
        manager = HardwareManager(mode="mock", selected_board="pi4-b")
        try:
            validate_pin_use(manager.board, 2, PinRole.SOFTWARE_PWM)
            manager.add_device("led", "led", {"pins": [2]})
            state = manager.set_brightness("led", 0.5)
            self.assertEqual(state["brightness"], 0.5)
        finally:
            manager.close()

    def test_led_turns_back_on_at_its_last_brightness(self) -> None:
        manager = HardwareManager(mode="mock")
        try:
            manager.add_device("led", "led", {"pins": [17]})
            self.assertEqual(manager.set_output("led", True)["brightness"], 1)
            manager.set_brightness("led", 0.5)
            self.assertEqual(manager.execute_action("led", "off")["brightness"], 0)
            self.assertEqual(manager.execute_action("led", "on")["brightness"], 0.5)
        finally:
            manager.close()

    def test_pulled_up_led_pin_returns_high_after_removal_with_either_polarity(self) -> None:
        for active_high in (True, False):
            with self.subTest(active_high=active_high):
                factory = MockFactory(pin_class=MockPWMPin)
                with patch.object(Device, "pin_factory", factory):
                    with create_driver("led", [2], {"active_high": active_high}, None) as led:
                        pin = led.pin
                        led.on()
                        self.assertEqual(pin.state, active_high)
                        led.off()
                        self.assertEqual(pin.state, not active_high)
                    self.assertEqual(pin.function, "input")
                    self.assertEqual(pin.state, 1)
