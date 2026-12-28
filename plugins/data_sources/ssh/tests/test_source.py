import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from backend.plugins.v2 import KINDS
from tests.support import driver


class SourceTests(unittest.TestCase):
    def test_source_manifest_exposes_the_panel(self):
        package = KINDS["ssh"]
        definition = package.contract("ssh").public_dict()
        self.assertEqual(definition["direction"], "source")
        self.assertEqual(definition["panels"]["source"], f"/api/plugin-assets/{package.id}/index.html")

    def test_ssh_uses_host_verification_and_no_local_shell(self):
        source = driver("ssh").SSH({'host': 'example.invalid', 'username': 'pi', 'port': 22, 'identity_file': '',
                      'known_hosts_file': '', 'timeout_seconds': 5}, MagicMock())
        with patch('subprocess.run',
                   return_value=SimpleNamespace(returncode=0, stdout='ok', stderr='')) as run:
            self.assertTrue(source.run('execute', {'command': 'echo ok'})['ok'])
        args = run.call_args.args[0]
        self.assertIn('StrictHostKeyChecking=yes', args)
        self.assertEqual(args[-2:], ['example.invalid', 'echo ok'])
        self.assertFalse(run.call_args.kwargs.get('shell', False))
