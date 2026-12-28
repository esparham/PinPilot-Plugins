import unittest
from unittest.mock import Mock, call, patch

from gpiozero import Device
from gpiozero.pins.mock import MockFactory

from backend.plugins.sdk import Context
from tests.support import driver

open_device = driver("infrared_receiver").open_device


class InfraredReceiverTests(unittest.TestCase):
    def test_decodes_full_frames_and_recovers_after_noise_and_repeat_frames(self):
        factory = MockFactory()
        self.addCleanup(factory.close)
        self.enterContext(patch.object(Device, "pin_factory", factory))
        clock = self.enterContext(patch("gpiozero.pins.mock.monotonic", return_value=0.0))
        publish, emit = Mock(), Mock()
        context = Context("ir", [17], [], True, publish, emit)
        receiver = open_device("infrared_receiver", {}, context)
        self.addCleanup(receiver.close)
        pin = factory.pin(17)

        def send(intervals):
            clock.return_value += 0.1
            pin.drive_low()
            level = False
            for duration in intervals:
                clock.return_value += duration
                level = not level
                if level:
                    pin.drive_high()
                else:
                    pin.drive_low()

        # A typical NEC code in the Pico library's bit order, with leading zeros.
        frame = [0.009, 0.0045]
        for bit in f"{0x00FF629D:032b}":
            frame.extend((0.00056, 0.00169 if bit == "1" else 0.00056))
        frame.append(0.00056)

        send(frame[:9])
        send([0.009, 0.00225, 0.00056])  # Short NEC repeat frame.
        send([*frame[:3], 0.003, *frame[4:]])  # Invalid data space.
        self.assertEqual(publish.call_args_list, [call({"code": None})])
        emit.assert_not_called()

        send(frame)
        send(frame)
        reading = {"code": "0xff629d"}
        self.assertEqual(publish.call_args_list, [call({"code": None}), call(reading), call(reading)])
        self.assertEqual(emit.call_args_list, [call("button_pressed", reading)] * 2)

        receiver.close()
        send(frame)
        self.assertEqual(emit.call_count, 2)
        reopened = open_device("infrared_receiver", {}, context)
        self.addCleanup(reopened.close)
        send(frame)
        self.assertEqual(emit.call_args_list, [call("button_pressed", reading)] * 3)
