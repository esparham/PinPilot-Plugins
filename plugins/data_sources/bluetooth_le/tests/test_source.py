import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from backend.plugins.v2 import KINDS
from tests.support import driver


class SourceTests(unittest.TestCase):
    def test_source_manifest_exposes_the_panel(self):
        package = KINDS["bluetooth_le"]
        definition = package.contract("bluetooth_le").public_dict()
        self.assertEqual(definition["direction"], "source")
        self.assertEqual(definition["panels"]["source"], f"/api/plugin-assets/{package.id}/index.html")

    def test_ble_action_returns_reading(self):
        context = MagicMock()
        source = driver("bluetooth_le").BluetoothLE({'timeout_seconds': 5}, context)
        result = {'hex': 'ff', 'text': '\ufffd', 'bytes_read': 1}
        with patch.object(source, 'perform', new=AsyncMock(return_value=result)):
            self.assertEqual(source.run('read', {'characteristic': '1234'}), result)
        context.publish.assert_called_once_with(result)
