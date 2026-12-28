import unittest

from backend.plugins.v2 import KINDS


class PluginTests(unittest.TestCase):
    def test_uses_the_host_generated_form(self):
        self.assertFalse(KINDS["script_source"].contract("script_source").panels)
