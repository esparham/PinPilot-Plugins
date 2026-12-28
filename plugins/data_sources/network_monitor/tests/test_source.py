import unittest
from unittest.mock import MagicMock, patch

from backend.plugins.v2 import KINDS
from tests.support import driver


class SourceTests(unittest.TestCase):
    def test_source_manifest_exposes_the_panel(self):
        package = KINDS["network_monitor"]
        definition = package.contract("network_monitor").public_dict()
        self.assertEqual(definition["direction"], "source")
        self.assertEqual(definition["panels"]["source"], f"/api/plugin-assets/{package.id}/index.html")

    def test_network_transitions(self):
        context = MagicMock()
        network = driver("network_monitor")
        monitor = network.NetworkMonitor({}, context)
        readings = [{'online': True, 'latency_ms': 1}, {'online': False, 'latency_ms': None},
                    {'online': True, 'latency_ms': 2}]
        with patch.object(network, 'check', side_effect=readings):
            for _ in readings:
                monitor.run('check', {})
        self.assertEqual([call.args[0] for call in context.emit.call_args_list], ['offline', 'online'])
