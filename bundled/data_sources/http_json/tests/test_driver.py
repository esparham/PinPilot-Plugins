from backend.plugins.data_sources.http_json.plugin import HttpJsonSource

import unittest


class PluginTests(unittest.TestCase):
    def test_invalid_request_json_is_rejected_before_polling(self) -> None:
        with self.assertRaisesRegex(ValueError, "headers_json must contain valid JSON"):
            HttpJsonSource({"url": "https://example.com", "headers_json": "{"})
