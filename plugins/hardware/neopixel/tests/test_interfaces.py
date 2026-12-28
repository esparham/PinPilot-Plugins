from unittest.mock import Mock

from backend.plugins.v2 import KINDS
from tests.support import driver
from tests.hardware import MockHardwareTestCase


class HardwareInterfaceTests(MockHardwareTestCase):
    def test_addressable_leds_connected_to_pico(self):
        self.addCleanup(KINDS["neopixel"].close)
        self.manager.add_device("pico", "pico_interface", {})
        self.manager.add_device("pixels", "neopixel", {
            "options": {"num_leds": 2, "color_order": "GRBW", "auto_show": False},
            "connection": {"interface_id": "pico", "terminals": {"DIN": "GP21"}},
        })
        result = self.manager.execute_action("pixels", "set_frame", {"pixels": [[1, 2, 3, 4], [5, 6, 7, 8]]})
        self.assertEqual(result["ports"]["shown_pixels"], [[0] * 4, [0] * 4])
        result = self.manager.execute_action("pixels", "show")
        self.assertEqual(result["ports"]["shown_pixels"], [[1, 2, 3, 4], [5, 6, 7, 8]])
        self.assertEqual(self.manager.pin_states("pico")["pins"]["GP21"], {
            "mode": "addressable_led_output", "frequency_hz": 800000, "source": "commanded",
        })
        result = self.manager.execute_action("pixels", "set_brightness", {"brightness": 128})
        self.assertEqual(result["ports"]["shown_pixels"], [[1, 2, 3, 4], [5, 6, 7, 8]])
        result = self.manager.execute_action("pixels", "show")
        self.assertEqual(result["ports"]["shown_pixels"], [[1, 1, 2, 2], [3, 3, 4, 4]])
        result = self.manager.execute_action("pixels", "off")
        self.assertEqual(result["ports"]["shown_pixels"], [[0] * 4, [0] * 4])

    def test_addressable_led_direct_gpio_keeps_legacy_actions(self):
        self.addCleanup(KINDS["neopixel"].close)
        self.manager.add_device("pixels", "neopixel", {"pins": [18], "options": {"num_leds": 2}})
        result = self.manager.execute_action("pixels", "fill", {"r": 1, "g": 2, "b": 3})
        self.assertEqual(result["ports"]["shown_pixels"], [[1, 2, 3], [1, 2, 3]])
        result = self.manager.execute_action("pixels", "set_brightness", {"brightness": 128})
        self.assertEqual(result["ports"]["shown_pixels"], [[1, 1, 2], [1, 1, 2]])
        result = self.manager.execute_action("pixels", "off")
        self.assertEqual(result["ports"]["shown_pixels"], [[0] * 3, [0] * 3])

    def test_addressable_led_driver_encodes_wire_order_and_batches_frames(self):
        NeoPixelDevice = driver("neopixel").NeoPixelDevice
        from backend.plugins.sdk import Context

        access = Mock()
        context = Context("pixels", [], [], True, Mock(), Mock(), access=access)
        pixels = NeoPixelDevice({"num_leds": 2, "color_order": "GRBW", "auto_show": False}, context)
        pixels.run("set_frame", {"pixels": [[1, 2, 3, 4], [5, 6, 7, 8]]})
        access.assert_not_called()
        pixels.run("show", {})
        access.assert_called_once_with("addressable_led_write", {
            "DIN": {"frequency": 800000, "data": "0201030406050708"},
        })
        access.side_effect = ValueError("disconnected")
        with self.assertRaisesRegex(ValueError, "disconnected"):
            pixels.run("off", {})
        self.assertEqual(pixels.state()["shown_pixels"], [[1, 2, 3, 4], [5, 6, 7, 8]])

    def test_addressable_led_brightness_resends_original_colors(self):
        NeoPixelDevice = driver("neopixel").NeoPixelDevice
        from backend.plugins.sdk import Context

        access = Mock()
        context = Context("pixels", [], [], True, Mock(), Mock(), access=access)
        pixels = NeoPixelDevice({"num_leds": 2, "color_order": "GRBW"}, context)
        original = [[255, 17, 127, 64], [3, 5, 7, 9]]
        pixels.run("set_frame", {"pixels": original})
        result = pixels.run("set_brightness", {"brightness": 1})
        self.assertEqual(result["shown_pixels"], [[1, 0, 0, 0], [0, 0, 0, 0]])
        access.assert_called_with("addressable_led_write", {
            "DIN": {"frequency": 800000, "data": "0001000000000000"},
        })
        result = pixels.run("set_brightness", {"brightness": 255})
        self.assertEqual(result["shown_pixels"], original)
        access.assert_called_with("addressable_led_write", {
            "DIN": {"frequency": 800000, "data": "11ff7f4005030709"},
        })
