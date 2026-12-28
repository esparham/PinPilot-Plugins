import unittest
from unittest.mock import MagicMock

from backend.plugins.v2 import KINDS
from backend.plugins.data_sources.system_monitor.plugin import SystemMonitor


class MonitorSourcesTests(unittest.TestCase):
    def test_system_monitor_source_manifest(self):
        package = KINDS["system_monitor"]
        definition = package.contract("system_monitor").public_dict()
        self.assertEqual(definition["direction"], "source")
        self.assertEqual(definition["panels"]["source"], f"/api/plugin-assets/{package.id}/index.html")

    def test_system_metrics(self):
        context = MagicMock()
        reading = SystemMonitor({'disk_path': '/'}, context).run('read', {})
        self.assertGreaterEqual(reading['cpu_percent'], 0)
        self.assertLessEqual(reading['memory_percent'], 100)
        self.assertGreater(reading['uptime_seconds'], 0)
        context.publish.assert_called_once_with(reading)
