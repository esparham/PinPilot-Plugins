from backend.plugins.runtime.gpiozero_factory import LGPIOLightSensor
from types import SimpleNamespace
from unittest.mock import Mock
from unittest.mock import PropertyMock
from unittest.mock import patch

import unittest


class PluginTests(unittest.TestCase):
    def test_lgpio_measures_charge_without_edge_callbacks(self) -> None:
        for pin_states, times, expected in (
            ([False, True], [0, 0.001, 0.002, 0.003], 0.7),
            ([False], [0, 0.001, 0.01], 0.0),
        ):
            with self.subTest(expected=expected):
                pin = Mock()
                type(pin).state = PropertyMock(side_effect=pin_states)
                sensor = SimpleNamespace(pin=pin, charge_time_limit=0.01)
                with patch("backend.plugins.runtime.gpiozero_factory.sleep"), \
                     patch("backend.plugins.runtime.gpiozero_factory.monotonic", side_effect=times):
                    self.assertAlmostEqual(LGPIOLightSensor._read(sensor), expected)
                pin.output_with_state.assert_called_once_with(False)
                pin.input_with_pull.assert_called_once_with('down')
