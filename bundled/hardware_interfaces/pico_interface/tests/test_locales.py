import unittest

from backend.plugins.core.package import Package
from tests.support import HOST


class PluginTests(unittest.TestCase):
    def test_english_and_german_manifest_locales_match(self):
        package = Package(HOST / "backend/plugins/hardware_interfaces/pico_interface", builtin=True)
        self.assertEqual(package.translations["en"].keys(), package.translations["de"].keys())
        for kind in package.devices:
            self.assertEqual(set(package.contract(kind).name), {"en", "de"})
