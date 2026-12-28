from pathlib import Path
import unittest

from tests.support import run_panel_test


class PanelTests(unittest.TestCase):
    def test_source_panel(self):
        suite = Path(__file__).parent
        run_panel_test(suite / "panel.mjs", suite.parent)
