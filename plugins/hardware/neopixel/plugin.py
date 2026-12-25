"""Addressable 1-wire RGB and RGBW LEDs."""

import re
import time
from contextlib import suppress

_HEX_COLOR_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")


def _clamp_channel(value: int) -> int:
    return max(0, min(255, int(value)))


def _clamp_brightness(value: int) -> int:
    return max(1, min(255, int(value)))


def _parse_hex_color(color: str) -> tuple[int, int, int]:
    match = _HEX_COLOR_RE.fullmatch(color.strip())
    if not match:
        raise ValueError("Color must be a 6-digit hex value like #ff00aa")
    raw = match.group(1)
    return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)


def _to_hex_color(rgb: list[int] | tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


class NeoPixelDevice:
    """Pixel buffer shared by local and interface-connected LEDs."""

    def __init__(self, options: dict, context) -> None:
        self.context = context
        self.num_leds = int(options.get("num_leds", 8))
        self.delay_ms = int(options.get("delay_ms", 1))
        self.auto_show = bool(options.get("auto_show", True))
        self.freq_hz = int(options.get("freq_hz", 800000))
        self.color_order = options.get("color_order", "GRB")
        self.channels = len(self.color_order)
        if context.access and self.freq_hz not in (400000, 800000):
            raise ValueError("Pico LED data rate must be 400000 or 800000 Hz")
        self.brightnessvalue = _clamp_brightness(options.get("initial_brightness", 255))
        # Keep the original colors so repeated dimming never loses channel precision.
        self.pixels: list[list[int]] = [[0] * self.channels for _ in range(self.num_leds)]
        self.shown_pixels: list[list[int]] = [[0] * self.channels for _ in range(self.num_leds)]
        self._last_color = (255, 255, 255, 0)
        self._strip = None
        self._color_fn = None

        if not context.mock and not context.access:
            import rpi_ws281x

            pin = int(context.pins[0])
            channel = 1 if pin in (13, 19) else 0
            self._color_fn = rpi_ws281x.Color
            self._strip = rpi_ws281x.PixelStrip(
                self.num_leds,
                pin,
                freq_hz=self.freq_hz,
                dma=10,
                invert=False,
                brightness=255,
                channel=channel,
                strip_type=getattr(rpi_ws281x, ("SK6812_STRIP_" if self.channels == 4 else "WS2811_STRIP_") + self.color_order),
            )
            self._strip.begin()

    def brightness(self, brightness: int | None = None) -> int:
        if brightness is None:
            return self.brightnessvalue
        self.brightnessvalue = _clamp_brightness(brightness)
        return self.brightnessvalue

    def _validate_pixel_index(self, index: int) -> int:
        idx = int(index)
        if not 0 <= idx < self.num_leds:
            raise ValueError(f"Pixel index {idx} is out of range (0..{self.num_leds - 1})")
        return idx

    def set_pixel(self, pixel_num: int, r: int, g: int, b: int, w: int = 0) -> None:
        idx = self._validate_pixel_index(pixel_num)
        self.pixels[idx] = [_clamp_channel(channel) for channel in (r, g, b, w)[:self.channels]]

    def scaled_pixels(self) -> list[list[int]]:
        scale = self.brightness() / 255
        return [[round(channel * scale) for channel in pixel] for pixel in self.pixels]

    def set_pixel_line(self, pixel1: int, pixel2: int, r: int, g: int, b: int, w: int = 0) -> None:
        left_pixel = self._validate_pixel_index(min(pixel1, pixel2))
        right_pixel = self._validate_pixel_index(max(pixel1, pixel2))
        for i in range(left_pixel, right_pixel + 1):
            self.set_pixel(i, r, g, b, w)

    def set_pixel_line_gradient(
        self,
        pixel1: int,
        pixel2: int,
        left_r: int,
        left_g: int,
        left_b: int,
        right_r: int,
        right_g: int,
        right_b: int,
    ) -> None:
        if pixel2 - pixel1 == 0:
            return
        left_pixel = self._validate_pixel_index(min(pixel1, pixel2))
        right_pixel = self._validate_pixel_index(max(pixel1, pixel2))
        span = right_pixel - left_pixel
        for i in range(span + 1):
            fraction = i / span
            red = round((right_r - left_r) * fraction + left_r)
            green = round((right_g - left_g) * fraction + left_g)
            blue = round((right_b - left_b) * fraction + left_b)
            self.set_pixel(left_pixel + i, red, green, blue)

    def rotate_left(self, num_of_pixels: int | None = 1) -> None:
        count = 1 if num_of_pixels is None else int(num_of_pixels)
        shift = count % self.num_leds
        if shift:
            self.pixels = self.pixels[shift:] + self.pixels[:shift]

    def rotate_right(self, num_of_pixels: int | None = 1) -> None:
        count = 1 if num_of_pixels is None else int(num_of_pixels)
        shift = count % self.num_leds
        if shift:
            self.pixels = self.pixels[-shift:] + self.pixels[:-shift]

    def fill(self, r: int, g: int, b: int, w: int = 0) -> None:
        r_c, g_c, b_c = _clamp_channel(r), _clamp_channel(g), _clamp_channel(b)
        if any((r_c, g_c, b_c, w)):
            self._last_color = (r_c, g_c, b_c, w)
        for i in range(self.num_leds):
            self.set_pixel(i, r_c, g_c, b_c, w)
        if self.delay_ms > 0 and not self.context.mock:
            time.sleep(self.delay_ms / 1000.0)

    def show(self) -> None:
        pixels = self.scaled_pixels()
        if self.context.access:
            order = ["RGBW".index(channel) for channel in self.color_order]
            frame = bytes(pixel[index] for pixel in pixels for index in order)
            self.context.access("addressable_led_write", {"DIN": {"data": frame.hex(), "frequency": self.freq_hz}})
        elif self._strip is not None and self._color_fn is not None:
            for i, pixel in enumerate(pixels):
                self._strip.setPixelColor(i, self._color_fn(*pixel))
            self._strip.show()
        if self.delay_ms > 0 and not self.context.mock:
            time.sleep(self.delay_ms / 1000.0)
        self.shown_pixels = pixels

    def state(self) -> dict:
        pixels = self.scaled_pixels()
        active_pixels = self.shown_pixels if self.auto_show else pixels
        lit = next((px for px in active_pixels if any(px)), None)
        return {
            "is_on": lit is not None,
            "brightness": self.brightnessvalue,
            "color": _to_hex_color(lit if lit is not None else [0, 0, 0]),
            "num_leds": self.num_leds,
            "pixels": pixels,
            "shown_pixels": [list(px) for px in self.shown_pixels],
        }

    def _publish_state(self) -> dict:
        snapshot = self.state()
        self.context.publish(snapshot)
        return snapshot

    def run(self, operation: str, inputs: dict) -> dict:
        if operation == "on":
            self.fill(*self._last_color)
            self.show()
        elif operation in ("off", "clear"):
            for i in range(self.num_leds):
                self.pixels[i] = [0] * self.channels
            if operation == "off" or self.auto_show:
                self.show()
        elif operation == "show":
            self.show()
        elif operation == "set_brightness":
            self.brightness(inputs["brightness"])
            if self.auto_show:
                self.show()
        elif operation == "set_color":
            r, g, b = _parse_hex_color(inputs["color"])
            self.fill(r, g, b)
            if self.auto_show:
                self.show()
        elif operation == "fill":
            self.fill(inputs["r"], inputs["g"], inputs["b"], inputs.get("w", 0))
            if self.auto_show:
                self.show()
        elif operation == "set_pixel":
            self.set_pixel(inputs["pixel_num"], inputs["r"], inputs["g"], inputs["b"], inputs.get("w", 0))
            if self.auto_show:
                self.show()
        elif operation == "set_pixel_line":
            self.set_pixel_line(
                inputs["pixel1"],
                inputs["pixel2"],
                inputs["r"],
                inputs["g"],
                inputs["b"],
                inputs.get("w", 0),
            )
            if self.auto_show:
                self.show()
        elif operation == "set_pixel_line_gradient":
            self.set_pixel_line_gradient(
                inputs["pixel1"],
                inputs["pixel2"],
                inputs["left_r"],
                inputs["left_g"],
                inputs["left_b"],
                inputs["right_r"],
                inputs["right_g"],
                inputs["right_b"],
            )
            if self.auto_show:
                self.show()
        elif operation == "set_frame":
            pixels = inputs["pixels"]
            if len(pixels) != self.num_leds or any(
                not isinstance(pixel, list) or len(pixel) != self.channels
                or any(type(channel) is not int or not 0 <= channel <= 255 for channel in pixel)
                for pixel in pixels
            ):
                raise ValueError("Frame must contain one RGB or RGBW byte array per LED")
            for i, pixel in enumerate(pixels):
                self.set_pixel(i, *pixel)
            if self.auto_show:
                self.show()
        elif operation == "rotate_left":
            self.rotate_left(inputs.get("num_of_pixels", 1))
            if self.auto_show:
                self.show()
        elif operation == "rotate_right":
            self.rotate_right(inputs.get("num_of_pixels", 1))
            if self.auto_show:
                self.show()
        else:
            raise ValueError(f"Unknown addressable LED operation: {operation}")

        return self._publish_state()

    def close(self) -> None:
        if self.context.access:
            self.pixels = [[0] * self.channels for _ in range(self.num_leds)]
            with suppress(ValueError, OSError, RuntimeError):
                self.show()
        elif self._strip is not None and self._color_fn is not None:
            try:
                for i in range(self.num_leds):
                    self._strip.setPixelColor(i, self._color_fn(0, 0, 0))
                self._strip.show()
            except Exception:
                pass
            self._strip = None


def open_device(kind: str, options: dict, context) -> NeoPixelDevice:
    device = NeoPixelDevice(options, context)
    context.publish(device.state())
    return device
