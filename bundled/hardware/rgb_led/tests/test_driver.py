from backend.devices.hardware import HardwareManager

import unittest


class PluginTests(unittest.TestCase):
    def test_rgb_initial_color_accepts_lists_and_saved_json_text(self) -> None:
        manager = HardwareManager(mode="mock")
        try:
            pins = [17, 18, 27]
            with self.assertRaisesRegex(ValueError, "three numbers between 0 and 1"):
                manager.add_device("rgb", "rgb_led", {"pins": pins, "options": {"initial_value": [0, "1", 0]}})
            for value in ([0, 0.5, 1], "[0, 0.5, 1]"):
                with self.subTest(initial_value=value):
                    state = manager.add_device("rgb", "rgb_led", {"pins": pins, "options": {"initial_value": value}})
                    self.assertEqual(state["value"], [0, 0.5, 1])
                    state = manager.execute_action("rgb", "set_color", {"color": "#017FFF"})
                    self.assertEqual(state["value"], [1 / 255, 127 / 255, 1])
                    state = manager.execute_action("rgb", "set_color", {"color": "#f00"})
                    self.assertEqual(state["value"], [1, 0, 0])
                    manager.remove("rgb")
        finally:
            manager.close()

    def test_rgb_led_restores_its_last_color_after_turning_off(self) -> None:
        manager = HardwareManager(mode="mock")
        try:
            manager.add_device("rgb", "rgb_led", {"pins": [17, 18, 27]})
            self.assertEqual(manager.set_output("rgb", True)["value"], [1, 1, 1])
            manager.execute_action("rgb", "set_color", {"color": "#017FFF"})
            self.assertEqual(manager.execute_action("rgb", "off")["value"], [0, 0, 0])
            self.assertEqual(manager.execute_action("rgb", "on")["value"], [1 / 255, 127 / 255, 1])
        finally:
            manager.close()
