from backend.plugins.hardware_interfaces.shift_register_74hc595 import plugin as shift_register
from unittest.mock import Mock
from unittest.mock import call
from unittest.mock import patch

from tests.hardware import MockHardwareTestCase


class PluginTests(MockHardwareTestCase):
    def test_shift_register_clock_sequence_across_writes(self):
        lines = Mock()
        with patch.object(shift_register, "DigitalOutputDevice", side_effect=[lines.data, lines.clock, lines.latch]):
            register = shift_register.ShiftRegister([17, 22, 27])
        self.addCleanup(register.close)
        register.exchange("digital_write", {"Q1": True})

        for enabled in (True, False) * 4:
            lines.reset_mock()
            register.exchange("digital_write", {"Q0": enabled})
            expected = [call.latch.off()]
            for bit in (False,) * 6 + (True, enabled):
                expected.extend([call.clock.off(), call.data.on() if bit else call.data.off(), call.clock.on()])
            self.assertEqual(lines.mock_calls, [*expected, call.latch.on()])
