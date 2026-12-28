from unittest.mock import Mock, call

from tests.hardware import MockHardwareTestCase


class HardwareInterfaceTests(MockHardwareTestCase):
    def test_encoder_keeps_cross_pin_order_and_workflow_events(self):
        from backend.plugins.runtime.interface_drivers import InterfaceEncoder
        from backend.plugins.sdk import Context

        publish, emit, access = Mock(), Mock(), Mock()
        context = Context("encoder", [], [], True, publish, emit, terminals=("A", "B"), access=access)
        encoder = InterfaceEncoder({"bounce_time": 0}, context)
        self.addCleanup(encoder.close)
        access.side_effect = [
            {name: {"session": "pico", "level": True, "edges": []} for name in ("A", "B")},
            {
                "A": {"session": "pico", "level": True, "edges": [[0, 1, 0], [2, 3, 1]]},
                "B": {"session": "pico", "level": True, "edges": [[1, 2, 0], [3, 4, 1]]},
            },
        ]
        encoder.run("_poll_interface", {})
        encoder.run("_poll_interface", {})
        self.assertEqual(emit.call_args_list, [call("clockwise", {"value": 1}), call("rotated", {"value": 1})])

    def test_action_via_pico(self):
        self.connect_to_pico("rotary_encoder")
        reading = self.manager.execute_action("device", "_poll_interface")
        self.assertEqual(reading["ports"]["value"], 0)
