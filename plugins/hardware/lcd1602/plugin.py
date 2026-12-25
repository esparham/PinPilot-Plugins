"""PinPilot v2 driver for the common PCF8574-backed HD44780 LCD1602."""

import time

from backend.plugins.runtime.interface_drivers import InterfaceI2C


WIDTH = 16
RAM_WIDTH = 40
GLYPHS = "①②③④⑤⑥⑦⑧"
DEFAULT_BUS = 1


def resolve(kind, options):
    bus = options.get("bus", DEFAULT_BUS)
    lines = [options.get("sda_gpio"), options.get("scl_gpio")]
    resource = {"type": "i2c", "bus": bus, "address": options["address"]}
    if bus != DEFAULT_BUS or any(pin is not None for pin in lines):
        resource["lines"] = lines
    return {"resources": [resource]}


def open_device(kind, options, context):
    bus = None
    if context.access:
        bus = InterfaceI2C(context, "i2c_write")
    elif not context.mock:
        from smbus2 import SMBus

        bus = SMBus(options.get("bus", DEFAULT_BUS))
    try:
        lcd = LCD1602(bus, options, context)
        context.publish(lcd.state())
        return lcd
    except Exception:
        if bus is not None:
            bus.close()
        raise


def _normalize(text):
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _cells(text):
    return [GLYPHS.index(char) if char in GLYPHS else ord(char)
            if " " <= char <= "~" else ord("?") for char in text]


class LCD1602:
    def __init__(self, bus, options, context):
        self.bus = bus
        self.options = options
        self.context = context
        self.reset()

    def _expander(self, value):
        if self.bus is not None:
            backlight = self.backlight == self.options["active_high_backlight"]
            self.bus.write_byte(self.options["address"], value | (0x08 if backlight else 0))

    def _nibble(self, nibble, rs=0):
        value = (nibble << 4) | rs
        self._expander(value)
        self._expander(value | 0x04)
        self._expander(value)

    def _byte(self, value, rs=0):
        if self.bus is not None:
            self._nibble(value >> 4, rs)
            self._nibble(value & 0x0F, rs)
            time.sleep(0.002 if rs == 0 and value in (1, 2) else 0.00005)

    def _address(self, address):
        row, column = divmod(address, RAM_WIDTH)
        self._byte(0x80 | (row * 0x40 + column))
        self.address = address

    def _visible_address(self, row, column=0):
        return row * RAM_WIDTH + (self.shift + column) % RAM_WIDTH

    def _entry_mode(self):
        self._byte(0x04 | (0x02 if self.direction == "left_to_right" else 0) | self.autoscroll)

    def _display_control(self):
        self._byte(0x08 | (self.display << 2) | (self.cursor << 1) | self.blink)

    def reset(self):
        self.backlight = self.options["backlight"]
        self.display, self.cursor, self.blink = True, False, False
        self.direction, self.autoscroll = "left_to_right", False
        if self.bus is not None:
            self._expander(0)
            time.sleep(0.05)
            for delay in (0.005, 0.0002, 0.0002):
                self._nibble(3)
                time.sleep(delay)
            self._nibble(2)
        self._byte(0x28)
        self._byte(0x08)
        self.clear()
        # CGRAM power-on contents are undefined. Start with eight blank glyphs.
        self._byte(0x40)
        for _ in range(64):
            self._byte(0, rs=1)
        self._address(0)
        self._display_control()
        self.write_text(self.options["initial_text"])

    def clear(self):
        self._byte(0x01)
        self.address = self.shift = 0
        self.ram = [ord(" ")] * (2 * RAM_WIDTH)
        self._entry_mode()

    def home(self):
        self._byte(0x02)
        self.address = self.shift = 0

    def set_cursor(self, row, column):
        self._address(self._visible_address(row, column))

    def write(self, text):
        step = 1 if self.direction == "left_to_right" else -1
        for char in _normalize(text[:160])[:80]:
            if char == "\n":
                row = 1 - self.address // RAM_WIDTH
                self.set_cursor(row, 0 if step == 1 else WIDTH - 1)
                continue
            code = _cells(char)[0]
            self._byte(code, rs=1)
            self.ram[self.address] = code
            self.address = (self.address + step) % len(self.ram)
            if self.autoscroll:
                self.shift = (self.shift + step) % RAM_WIDTH

    def _replace_rows(self, rows):
        """Write in visible coordinates while keeping the current cursor and entry mode."""
        address = self.address
        self._byte(0x06)
        try:
            for row, cells in rows:
                start = self._visible_address(row)
                self._address(start)
                for column, code in enumerate(cells):
                    target = self._visible_address(row, column)
                    if column and target % RAM_WIDTH == 0:
                        self._address(target)
                    self._byte(code, rs=1)
                    self.ram[target] = code
        finally:
            self._address(address)
            self._entry_mode()

    @staticmethod
    def _line(text):
        first = _normalize(text).partition("\n")[0]
        return _cells(first[:WIDTH].ljust(WIDTH))

    def write_line(self, row, text):
        self._replace_rows([(row, self._line(text))])

    def write_text(self, text):
        first, _, second = _normalize(text).partition("\n")
        self._replace_rows([(0, self._line(first)), (1, self._line(second))])

    def set_backlight(self, enabled):
        previous = self.backlight
        self.backlight = enabled
        try:
            self._expander(0)
        except OSError:
            self.backlight = previous
            raise

    def set_display(self, enabled):
        self.display = enabled
        self._display_control()

    def set_cursor_visible(self, enabled):
        self.cursor = enabled
        self._display_control()

    def set_blink(self, enabled):
        self.blink = enabled
        self._display_control()

    def set_text_direction(self, direction):
        self.direction = direction
        self._entry_mode()

    def set_autoscroll(self, enabled):
        self.autoscroll = enabled
        self._entry_mode()

    def shift_display(self, direction, positions):
        for _ in range(positions):
            self._byte(0x18 if direction == "left" else 0x1C)
            self.shift = (self.shift + (1 if direction == "left" else -1)) % RAM_WIDTH

    def move_cursor(self, direction, positions):
        step = 1 if direction == "right" else -1
        self._address((self.address + step * positions) % len(self.ram))

    def define_glyph(self, slot, pixels):
        if len(pixels) != 8:
            raise ValueError("A custom glyph requires exactly eight pixel rows")
        self._byte(0x06)
        self._byte(0x40 | (slot << 3))
        try:
            for row in pixels:
                self._byte(row, rs=1)
        finally:
            self._address(self.address)
            self._entry_mode()

    def write_glyph(self, slot):
        self.write(GLYPHS[slot])

    def scroll_text(self, row, text, interval_ms, direction):
        if "\n" in _normalize(text) or len(text) > 64:
            raise ValueError("Scroll text must be a single line of up to 64 characters")
        cells = _cells(text.ljust(WIDTH))
        offsets = range(len(cells) - WIDTH + 1)
        if (len(offsets) - 1) * interval_ms > 6000:
            raise ValueError("Scroll delays exceed six seconds, shorten the text or interval")
        if direction == "right":
            offsets = reversed(offsets)
        for frame, offset in enumerate(offsets):
            if frame:
                time.sleep(interval_ms / 1000)
            self._replace_rows([(row, cells[offset:offset + WIDTH])])

    def flash_message(self, text, repeats, on_ms, off_ms):
        saved = [(row, self._visible_cells(row)) for row in range(2)]
        display = self.display
        try:
            self.write_text(text)
            for count in range(repeats):
                if count:
                    self.set_display(False)
                    time.sleep(off_ms / 1000)
                self.set_display(True)
                time.sleep(on_ms / 1000)
        finally:
            self._replace_rows(saved)
            self.set_display(display)

    def _visible_cells(self, row):
        return [self.ram[self._visible_address(row, column)] for column in range(WIDTH)]

    def state(self):
        lines = ["".join(GLYPHS[cell] if cell < 8 else chr(cell)
                         for cell in self._visible_cells(row)) for row in range(2)]
        row, column = divmod(self.address, RAM_WIDTH)
        column = (column - self.shift) % RAM_WIDTH
        return {
            "line_1": lines[0], "line_2": lines[1],
            "cursor_row": row, "cursor_column": column if column < WIDTH else -1,
            "backlight_enabled": self.backlight, "display_enabled": self.display,
            "cursor_enabled": self.cursor, "blink_enabled": self.blink,
            "text_direction": self.direction, "autoscroll_enabled": self.autoscroll,
        }

    def run(self, name, parameters):
        if name == "read_state":
            return self.state()
        # PinPilot validates action names and arguments against plugin.json.
        getattr(self, name)(**parameters)
        self.context.publish(self.state())
        return {}

    def close(self):
        if self.bus is not None:
            try:
                self.set_backlight(False)
            finally:
                self.bus.close()
