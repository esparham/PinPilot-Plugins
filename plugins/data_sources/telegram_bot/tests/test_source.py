import unittest


from backend.plugins.v2 import KINDS
from tests.support import driver


class SourceTests(unittest.TestCase):
    def test_source_manifest_exposes_the_panel(self):
        package = KINDS["telegram_bot"]
        definition = package.contract("telegram_bot").public_dict()
        self.assertEqual(definition["direction"], "source")
        self.assertEqual(definition["panels"]["source"], f"/api/plugin-assets/{package.id}/index.html")

    def test_telegram_polling(self):
        resolve = driver("telegram_bot").resolve
        actions = resolve('telegram_bot', {'poll_enabled': True, 'poll_interval_seconds': 5})['actions']
        self.assertTrue(next(action for action in actions if action['name'] == 'poll_updates')['always_sample'])
        self.assertEqual(resolve('telegram_bot', {'poll_enabled': False}), {})
