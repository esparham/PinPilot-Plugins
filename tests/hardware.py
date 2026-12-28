"""Mock hardware managers for behavior tests that need a PinPilot host."""
import unittest

from backend.devices.hardware import HardwareManager
from backend.plugins.v2 import KINDS, PACKAGES


class MockHardwareTestCase(unittest.TestCase):
    def setUp(self):
        self.manager = HardwareManager("mock")
        for package in PACKAGES.values():
            self.addCleanup(package.close)
        self.addCleanup(self.manager.close)

    def connect_to_pico(self, kind, *, endpoints=None):
        self.manager.add_device("pico", "pico_interface", {})
        terminals = KINDS[kind].contract(kind).terminals
        if endpoints is None:
            endpoints = [f"GP{i + 2}" for i in range(len(terminals))]
        self.connect_device(kind, "pico", terminals, endpoints)

    def connect_to_shift_register(self, kind):
        self.manager.add_device("register", "shift_register_74hc595", {"pins": [20, 21, 22]})
        terminals = KINDS[kind].contract(kind).terminals
        endpoints = [f"Q{i}" for i in range(len(terminals))]
        self.connect_device(kind, "register", terminals, endpoints)

    def connect_device(self, kind, interface_id, terminals, endpoints):
        self.manager.add_device("device", kind, {"connection": {
            "interface_id": interface_id,
            "terminals": dict(zip((terminal["id"] for terminal in terminals), endpoints, strict=True)),
        }})
