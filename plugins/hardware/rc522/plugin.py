"""Scan ISO 14443-A tags and access authenticated MIFARE Classic data blocks.

Card operations adapted from the supplied My Techno Talent MicroPython driver.
See LICENSE for attribution.
"""

from contextlib import ExitStack
from functools import reduce
from itertools import islice
from operator import xor
from time import monotonic, sleep

from gpiozero import DigitalOutputDevice

from backend.plugins.runtime.gpiozero_factory import open_bus, release_gpio_pins
from backend.plugins.runtime.interface_drivers import InterfaceSPI


COMMAND, IRQ, ERROR, FIFO, FIFO_LEVEL, CONTROL, FRAMING = 1, 4, 6, 9, 10, 12, 13
STATUS2 = 8
CLASSIC_BLOCKS = {0x09: 20, 0x08: 64, 0x18: 256}
BLOCK_SIZE = 16


class InterfaceReset:
    def __init__(self, context):
        self.access = context.access

    def off(self):
        self.access("digital_write", {"RST": False})

    def on(self):
        self.access("digital_write", {"RST": True})

    def close(self):
        self.off()


class RC522:
    def __init__(self, context, cleanup):
        self.interface = bool(context.access)
        self.reset_pin = InterfaceReset(context) if context.access else DigitalOutputDevice(context.pins[-1], initial_value=False)
        if not context.access:
            cleanup.callback(release_gpio_pins, context.pins[-1:])
        cleanup.callback(self.reset_pin.close)
        self.spi = (InterfaceSPI(context, speed=1_000_000) if context.access
                    else open_bus("spi_custom", {"max_speed_hz": 1_000_000}))
        cleanup.callback(self.spi.close)
        self.reset()

    def reset(self):
        self.reset_pin.off()
        sleep(0.001)
        self.reset_pin.on()
        sleep(0.05)
        if self.read(0x37) in (0x00, 0xFF):  # VersionReg
            raise OSError("RC522 did not respond on SPI0 CE0. Check wiring and 3.3 V power.")
        self.write(0x2A, 0x80)  # Start the timer automatically after transmit.
        self.write(0x2B, 0xA9)  # 40 kHz timer, with a 10 ms reload.
        self.write(0x2C, 0x01)
        self.write(0x2D, 0x90)
        self.write(0x11, 0x3D)  # ISO 14443-A CRC preset.
        self.write(0x15, 0x40)  # Force 100% ASK.
        self.set_antenna(True)

    def set_antenna(self, enabled):
        self.write(0x14, (self.read(0x14) & ~0x03) | (0x03 if enabled else 0))

    def read(self, register):
        return self.spi.xfer2([0x80 | (register << 1), 0])[1]

    def write(self, register, *values):
        self.spi.xfer2([register << 1, *values])

    def load_frame(self, frame):
        self.write(COMMAND, 0x00)  # Idle
        self.write(IRQ, 0x7F)
        self.write(FIFO_LEVEL, 0x80)
        self.write(FIFO, *frame)

    def wait_for(self, interrupt):
        deadline = monotonic() + (0.25 if self.interface else 0.04)
        while monotonic() < deadline:
            irq = self.read(IRQ)
            if irq & 0x03:  # Error or timer interrupt.
                return False
            if irq & interrupt:
                return (self.read(ERROR) & 0x1B) == 0
            sleep(0.0002)
        raise OSError("Timed out waiting for the RC522")

    def transceive(self, frame, last_bits=0, response_bits=0):
        self.load_frame(frame)
        self.write(FRAMING, last_bits)
        self.write(COMMAND, 0x0C)
        self.write(FRAMING, 0x80 | last_bits)
        if not self.wait_for(0x30) or self.read(CONTROL) & 0x07 != response_bits:
            return b""
        return bytes(self.read(FIFO) for _ in range(self.read(FIFO_LEVEL)))

    def crc(self, frame):
        self.write(COMMAND, 0)
        self.write(0x05, 0x04)  # Clear the CRC interrupt.
        self.write(FIFO_LEVEL, 0x80)
        self.write(FIFO, *frame)
        self.write(COMMAND, 0x03)  # Calculate CRC.
        deadline = monotonic() + (0.25 if self.interface else 0.01)
        while monotonic() < deadline:
            if self.read(0x05) & 0x04:
                return bytes((self.read(0x22), self.read(0x21)))
            sleep(0.0002)
        raise OSError("Timed out calculating the RC522 CRC")

    def select_tag(self):
        # WUPA also detects a tag we halted on the previous poll.
        if len(self.transceive(b"\x52", last_bits=7)) != 2:
            return None
        uid = bytearray()
        for cascade in (0x93, 0x95, 0x97):
            part = self.transceive(bytes((cascade, 0x20)))
            if len(part) != 5 or reduce(xor, part):
                return None
            select = bytes((cascade, 0x70)) + part
            ack = self.transceive(select + self.crc(select))
            if len(ack) != 3 or ack[1:] != self.crc(ack[:1]):
                return None
            if ack[0] & 0x04:
                if cascade == 0x97 or part[0] != 0x88:
                    return None
                uid.extend(part[1:4])
                continue
            uid.extend(part[:4])
            return uid.hex().upper(), ack[0]
        return None

    def halt(self):
        frame = b"\x50\x00"
        self.transceive(frame + self.crc(frame))

    def read_uid(self):
        tag = self.select_tag()
        if tag is not None:
            self.halt()
            return tag[0]
        return None

    def authenticate(self, block, key, key_type, uid):
        self.load_frame(bytes((0x60 if key_type == "A" else 0x61, block)) + key + bytes.fromhex(uid)[-4:])
        self.write(FRAMING, 0)
        self.write(COMMAND, 0x0E)
        if not self.wait_for(0x10) or not self.read(STATUS2) & 0x08:
            raise ValueError(f"MIFARE Classic authentication failed at block {block}")

    def read_block(self, block):
        frame = bytes((0x30, block))
        reply = self.transceive(frame + self.crc(frame))
        data = reply[:BLOCK_SIZE]
        if len(reply) != BLOCK_SIZE + 2 or reply[BLOCK_SIZE:] != self.crc(data):
            raise ValueError(f"Could not read block {block}")
        return data

    def write_block(self, block, data):
        for frame in (bytes((0xA0, block)), data):
            reply = self.transceive(frame + self.crc(frame), response_bits=4)
            if len(reply) != 1 or reply[0] & 0x0F != 0x0A:
                raise ValueError(f"Tag did not acknowledge writing block {block}")


def block_sector(block):
    return block // 4 if block < 128 else 32 + (block - 128) // 16


def data_blocks(first, count, limit):
    def is_data(block):
        return block != 0 and block_sector(block) == block_sector(block + 1)

    if not is_data(first):
        raise ValueError("Choose a data block. Block 0 and sector trailers are reserved.")
    blocks = list(islice((block for block in range(first, limit) if is_data(block)), count))
    if len(blocks) != count:
        raise ValueError("The requested blocks exceed the tag's capacity")
    return blocks


def hex_bytes(value, label):
    try:
        return bytes.fromhex(value)
    except ValueError:
        raise ValueError(f"{label} must contain hexadecimal bytes") from None


class Reader:
    def __init__(self, options, context):
        self.context = context
        self.uid = None
        self.misses = 0
        self.mock_uid = None
        self.mock_blocks = {}
        self.key = options.get("key")
        self.key_type = options["key_type"]
        self.antenna_enabled = True
        with ExitStack() as cleanup:
            self.chip = None if context.mock else RC522(context, cleanup)
            context.publish({"uid": None})
            self.cleanup = cleanup.pop_all()

    def run(self, operation, inputs):
        if operation == "_simulate_tag":
            if not self.context.mock:
                raise ValueError("Tag simulation is only available in mock mode")
            self.mock_uid = inputs["uid"]
            return
        if operation in {"read_blocks", "write_blocks", "clear_blocks", "read_presented_blocks", "write_presented_blocks"}:
            return self.access_blocks(operation, inputs)
        if operation == "reset_reader":
            if self.chip is not None:
                self.chip.reset()
            self.antenna_enabled = True
            return {"antenna_enabled": True}
        if operation == "set_antenna":
            enabled = inputs["enabled"]
            if self.chip is not None:
                self.chip.set_antenna(enabled)
            self.antenna_enabled = enabled
            return {"antenna_enabled": enabled}
        if operation == "scan_tag":
            uid = self.scan()
            self.misses = self.misses + 1 if uid is None and self.uid is not None else 0
            if uid is not None or self.misses >= 2:
                self.update(uid)
            return {"uid": uid}
        raise ValueError(f"Unknown RC522 operation: {operation}")

    def scan(self):
        if not self.antenna_enabled:
            return None
        return self.mock_uid if self.chip is None else self.chip.read_uid()

    def access_blocks(self, operation, inputs):
        expected = None
        if "uid" in inputs:
            uid = hex_bytes(inputs["uid"], "Tag UID")
            if len(uid) not in (4, 7):
                raise ValueError("MIFARE Classic requires a 4- or 7-byte UID")
            expected = uid.hex().upper()
        if not self.key:
            raise ValueError("Set the MIFARE Classic key in the reader's hardware settings")
        key = hex_bytes(self.key, "MIFARE Classic key")
        data = None
        if operation in {"write_blocks", "write_presented_blocks"}:
            text = inputs.get("text", "")
            data_hex = inputs.get("data_hex", "")
            if bool(text) == bool(data_hex):
                raise ValueError("Enter either text or hex data")
            if text:
                data = text.encode("utf-8")
                data += bytes(-len(data) % BLOCK_SIZE)
            else:
                data = hex_bytes(data_hex, "Data")
                if not data or len(data) % BLOCK_SIZE:
                    raise ValueError("Supply exactly 16 data bytes per block")
            count = len(data) // BLOCK_SIZE
        else:
            count = inputs["count"]
            if operation == "clear_blocks":
                data = bytes(count * BLOCK_SIZE)
        if not self.antenna_enabled:
            raise ValueError("The reader's antenna is off")
        chip = self.chip
        tag = chip.select_tag() if chip else (self.mock_uid, 0x08)
        if tag is None or tag[0] is None:
            raise ValueError("Present a tag to the reader")
        written = []
        try:
            actual, sak = tag
            if expected is not None and actual != expected:
                raise ValueError("The tag on the reader does not match the requested UID")
            if sak not in CLASSIC_BLOCKS:
                raise ValueError("Tag does not support MIFARE Classic data blocks")
            blocks = data_blocks(inputs["block"], count, CLASSIC_BLOCKS[sak])
            result = bytearray()
            sector = None
            for index, block in enumerate(blocks):
                next_sector = block_sector(block)
                if chip is not None and next_sector != sector:
                    chip.authenticate(block, key, self.key_type, actual)
                    sector = next_sector
                if data is None:
                    result.extend(chip.read_block(block) if chip else
                                  self.mock_blocks.get((actual, block), bytes(BLOCK_SIZE)))
                else:
                    chunk = data[index * BLOCK_SIZE:(index + 1) * BLOCK_SIZE]
                    if chip is not None:
                        chip.write_block(block, chunk)
                    else:
                        self.mock_blocks[actual, block] = chunk
                    written.append(block)
            if data is None:
                try:
                    decoded = result.rstrip(b"\x00").decode("utf-8")
                except UnicodeDecodeError:
                    decoded = None
                return {"uid": actual, "blocks": blocks, "data_hex": result.hex().upper(), "text": decoded}
            return {"uid": actual, "blocks": blocks, "data_hex": data.hex().upper()}
        except (ValueError, OSError) as exc:
            if written:
                raise ValueError(f"{exc}. Blocks already written: {', '.join(map(str, written))}") from exc
            raise
        finally:
            if chip is not None:
                try:
                    chip.halt()
                finally:
                    chip.write(STATUS2, chip.read(STATUS2) & ~0x08)

    def update(self, uid):
        if uid == self.uid:
            return
        self.uid = uid
        payload = {"uid": uid}
        self.context.publish(payload)
        if uid is not None:
            self.context.emit("tag_scanned", payload)

    def close(self):
        self.cleanup.close()


def resolve(kind, options):
    if options.get("key") and len(hex_bytes(options["key"], "MIFARE Classic key")) != 6:
        raise ValueError("MIFARE Classic key must contain six hexadecimal bytes")
    return {"resources": [
        {"type": "spi", "bus": 0, "chip_select": 0},
        {"type": "gpio", "pin": 25},
    ]}


def open_device(kind, options, context):
    return Reader(options, context)
