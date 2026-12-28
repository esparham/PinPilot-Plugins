from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from backend.plugins.data_sources.file_reader.plugin import open_device


class FileReaderTests(unittest.TestCase):
    def test_read_decodes_json_and_publishes_false(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "reading.json"
            path.write_text('{"enabled":false}')
            context = Mock()
            reader = open_device("file_reader", {"path": str(path), "decode": "json"}, context)
            result = reader.run("read", {})
            self.assertEqual(result, {"contents": {"enabled": False}, "enabled": False})
            context.publish.assert_called_once_with(result)
