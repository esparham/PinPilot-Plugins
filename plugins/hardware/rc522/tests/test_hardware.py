import unittest
from unittest.mock import Mock, call

from tests.support import driver


class RC522Tests(unittest.TestCase):
    def test_reads_cascade_uid_without_checksum_or_cascade_marker(self):
        chip = object.__new__(driver("rc522").RC522)
        first = bytes.fromhex("88041234AA")
        second = bytes.fromhex("56789ABC08")
        chip.transceive = Mock(side_effect=[
            b"\x00\x44", first, b"\x04\x00\x00", second, b"\x00\x00\x00", b"",
        ])
        chip.crc = Mock(return_value=b"\x00\x00")
        self.assertEqual(chip.read_uid(), "04123456789ABC")
        self.assertEqual(chip.transceive.call_args_list, [
            call(b"\x52", last_bits=7),
            call(b"\x93\x20"),
            call(b"\x93\x70" + first + b"\x00\x00"),
            call(b"\x95\x20"),
            call(b"\x95\x70" + second + b"\x00\x00"),
            call(b"\x50\x00\x00\x00"),
        ])

    def test_write_sends_data_only_after_four_bit_acknowledgment(self):
        chip = object.__new__(driver("rc522").RC522)
        chip.crc = Mock(return_value=b"\x00\x00")
        data = bytes(range(16))
        chip.transceive = Mock(side_effect=[b"\x0A", b"\x0A"])
        chip.write_block(4, data)
        self.assertEqual(chip.transceive.call_args_list, [
            call(b"\xA0\x04\x00\x00", response_bits=4),
            call(data + b"\x00\x00", response_bits=4),
        ])
        chip.transceive = Mock(return_value=b"\x00")
        with self.assertRaisesRegex(ValueError, "did not acknowledge writing block 4"):
            chip.write_block(4, data)
        chip.transceive.assert_called_once()
