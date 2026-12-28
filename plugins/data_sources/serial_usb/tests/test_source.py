import unittest
from unittest.mock import MagicMock, patch

from backend.plugins.v2 import KINDS
from tests.support import driver


class SourceTests(unittest.TestCase):
    def test_source_manifest_exposes_the_panel(self):
        package = KINDS["serial_usb"]
        definition = package.contract("serial_usb").public_dict()
        self.assertEqual(definition["direction"], "source")
        self.assertEqual(definition["panels"]["source"], f"/api/plugin-assets/{package.id}/index.html")

    def test_serial_binary_exchange(self):
        context = MagicMock()
        serial = driver("serial_usb").SerialUSB({}, context)
        port = MagicMock()
        port.read.return_value = b'\x00\xff'
        with patch.object(serial, 'connect', return_value=port):
            result = serial.run('exchange', {'data': 'ff00', 'encoding': 'hex', 'max_bytes': 2})
        port.write.assert_called_once_with(b'\xff\x00')
        self.assertEqual(result['hex'], '00ff')
