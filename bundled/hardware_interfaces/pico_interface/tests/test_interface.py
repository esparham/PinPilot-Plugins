from backend.plugins.v2 import KINDS
from backend.plugins.v2 import READ_STATE
from pathlib import Path
from unittest.mock import Mock
from unittest.mock import call
from unittest.mock import patch
import tempfile

from tests.hardware import MockHardwareTestCase


class PluginTests(MockHardwareTestCase):
    def test_pico_models_share_pinout_but_only_wireless_supports_mqtt(self):
        wired = "pico_wired_interface"
        wireless = "pico_interface"  # Keep existing MQTT configurations compatible.
        package = KINDS[wired]
        plain, wifi = package.devices[wired], package.devices[wireless]
        for field in ("hardware_interface", "actions", "events"):
            self.assertEqual(plain[field], wifi[field])
        for device, expected in ((plain, ["serial", "uart"]), (wifi, ["serial", "uart", "mqtt"])):
            fields = {field["name"]: field for field in device["options"]}
            self.assertEqual([item["value"] for item in fields["transport"]["options"]], expected)
            self.assertEqual("wifi_ssid" in fields, "mqtt" in expected)
        with self.assertRaisesRegex(ValueError, "transport"):
            package.resolve(wired, {"transport": "mqtt"})
        self.manager.add_device("wired", wired, {"options": {"transport": "uart", "monitor_analog": "GP26"}})

    def test_pico_input_interface_events_only_fire_on_transitions(self):
        from backend.plugins.hardware_interfaces.pico_interface.plugin import Pico

        context = Mock(access=None, mock=True)
        pico = Pico({"board_id": "mock", "transport": "serial"}, context)
        with patch.object(pico, "transfer", side_effect=[
            {"GP2": {"session": "one", "edges": []}},
            {"GP2": {"session": "one", "edges": [True, False]}},
            {"GP2": {"session": "two", "edges": [True]}},
        ]):
            for _ in range(3):
                pico.exchange("digital_edges", {"GP2": None})
        self.assertEqual(context.emit.call_args_list, [
            call("falling_edge", {"pin": "GP2", "value": False}),
            call("rising_edge", {"pin": "GP2", "value": True}),
        ])
        context.emit.reset_mock()
        with patch.object(pico, "transfer", side_effect=[{"GP26": 0.1}, {"GP26": 0.8}, {"GP26": 0.3}]):
            for _ in range(3):
                pico.exchange("analog_read", {"GP26": None})
        self.assertEqual(context.emit.call_args_list, [
            call("above_threshold", {"pin": "GP26", "value": 0.8, "threshold": 0.5}),
            call("below_threshold", {"pin": "GP26", "value": 0.3, "threshold": 0.5}),
        ])

        context.emit.reset_mock()
        request = dict.fromkeys(("GP2", "GP3"), {"pull": "up", "debounce_us": 0})
        with patch.object(pico, "transfer", side_effect=[
            {"GP2": {"session": "three", "edges": []}, "GP3": {"session": "three", "edges": []}},
            {"GP2": {"session": "three", "edges": [[2, 20, True]]},
             "GP3": {"session": "three", "edges": [[1, 10, False]]}},
        ]):
            pico.exchange("gpio_edges", request)
            pico.exchange("gpio_edges", request)
        self.assertEqual(context.emit.call_args_list, [
            call("falling_edge", {"pin": "GP3", "value": False}),
            call("rising_edge", {"pin": "GP2", "value": True}),
        ])

        hardware = self.manager
        hardware.add_device("monitor", "pico_interface", {"options": {"monitor_gpio": "GP2", "monitor_analog": "GP26"}})
        definition = hardware.definition("monitor")
        commands = {"connect", "disconnect", "reset", "soft_reset", "bootloader", "sleep", "info", "df",
                    "ls", "gc", "repl", "eval", "exec", "run", "mount", "umount"}
        self.assertEqual({event["name"] for event in definition.events},
                         {"rising_edge", "falling_edge", "above_threshold", "below_threshold", "value_changed"}
                         | {"completed_" + command for command in commands})
        self.assertFalse({"GP2", "GP26"} & {endpoint["id"] for endpoint in definition.hardware_interface["endpoints"]})
        self.assertEqual(hardware.execute_action("monitor", "check_connection")["ports"], {"GP26": 0.0})

    def test_pico_commands_use_selected_transport(self):
        from backend.plugins.hardware_interfaces.pico_interface.plugin import Pico

        for transport in ("serial", "uart", "mqtt"):
            with self.subTest(transport=transport):
                pico = Pico({"board_id": "test", "transport": transport, "serial_path": "/dev/ttyACM0"}, Mock(mock=False))
                channel = "network" if transport == "mqtt" else "serial"
                reply = {"board": "test", "version": 1, "result": {"output": "ok"}}
                with patch.object(pico, channel, return_value=reply) as send:
                    with self.assertRaisesRegex(ValueError, "Enable remote Python"):
                        pico.run("eval", {"source": "1+1"})
                    with self.assertRaisesRegex(ValueError, "does not match"):
                        pico.run("connect", {"target": "/dev/ttyACM9"})
                    pico.run("disconnect", {})
                    pico.run("check_connection", {})
                    send.assert_not_called()
                    pico.run("connect", {})
                    self.assertEqual(send.call_args.args[0]["capability"], "hello")
                    self.assertEqual(pico.run("info", {}), reply["result"])
                    self.assertEqual(send.call_args.args[0]["values"], {"command": "info"})
                    pico.options["allow_python"] = True
                    with self.assertRaisesRegex(ValueError, "limit"):
                        pico.run("run", {"source": "x" * 9000})

    def test_pico_firmware_commands(self):
        machine = Mock()
        firmware = self.pico_firmware(machine)
        command = firmware["board_command"]
        settings = Mock(ALLOW_PYTHON=False)
        with patch.dict("sys.modules", settings=settings), patch.object(firmware["time"], "sleep_ms", create=True):
            with self.assertRaisesRegex(ValueError, "Enable remote Python"):
                command({"command": "eval", "source": "1+1"})
            settings.ALLOW_PYTHON = True
            command({"command": "repl", "source": "x = 5"})
            self.assertEqual(command({"command": "eval", "source": "x+2"}), "7\n")
            self.assertEqual(command({"command": "run", "source": "x=1; print(x)"}), "1\n")
            self.assertEqual(command({"command": "repl", "source": "x"}), "5\n")
            command({"command": "exec", "source": "x=9", "no_follow": True})
            self.assertEqual(firmware["console"]["x"], 5)
            firmware["after_reply"]()
            self.assertEqual(firmware["console"]["x"], 9)
            for name in ("reset", "soft_reset", "bootloader"):
                command({"command": name})
                getattr(machine, name).assert_not_called()
                firmware["after_reply"]()
                getattr(machine, name).assert_called_once()
            folder = firmware["RemoteFolder"]({"lib/a.py": "x=1"})
            self.assertEqual(folder.open("/lib/a.py").read(), "x=1")
            with self.assertRaises(OSError):
                folder.open("/lib/a.py", "w")

    def test_pico_firmware_extended_protocol_dispatch(self):
        machine = Mock()
        machine.Pin.side_effect = lambda number, *args, **kwargs: Mock(number=number)
        firmware = self.pico_firmware(machine)
        exchange = firmware["exchange"]
        self.assertIn("encoder_read", exchange("hello", {})["capabilities"])
        exchange("tone_write", {"GP2": {"frequency": 440, "duty": 0.5}})
        self.assertEqual(machine.PWM.call_args.kwargs, {"freq": 440, "duty_u16": 32768})
        firmware["timed_counter"] = Mock(return_value=(12, 100000))
        self.assertEqual(exchange("encoder_read", {"GP4": {}, "GP5": None}), {"GP4": 12})
        self.assertEqual(exchange("frequency_read", {"GP6": {}}), {"GP6": 120})
        firmware["step_pulses"] = Mock()
        with patch.object(firmware["time"], "sleep_us", create=True):
            exchange("stepper_write", {"GP8": {"steps": 20, "frequency": 1000, "direction": 1}, "GP9": None})
        firmware["step_pulses"].assert_called_once_with(8, 20, 1000)
        with self.assertRaisesRegex(ValueError, "UART"):
            exchange("uart_transfer", {"GP2": {"baudrate": 9600}, "GP3": None})

    def test_pico_firmware_addressable_led_frame(self):
        machine = Mock()
        machine.Pin.side_effect = lambda number, *args, **kwargs: Mock(number=number)
        firmware = self.pico_firmware(machine)
        with patch.object(firmware["time"], "sleep_us", create=True) as delay:
            firmware["exchange"]("addressable_led_write", {"GP2": {"frequency": 800000, "data": "02010304"}})
        signal, encoding, timing, frame = machine.bitstream.call_args.args
        self.assertEqual(signal.number, 2)
        self.assertEqual((encoding, timing, frame), (0, (400, 850, 800, 450), bytes([2, 1, 3, 4])))
        delay.assert_called_once_with(300)
        self.assertEqual(firmware["pin_modes"][2], "addressable_led_output")
        self.assertEqual(firmware["led_frequencies"][2], 800000)
        with self.assertRaises(ValueError):
            firmware["exchange"]("addressable_led_write", {"GP2": {"frequency": 800000, "data": "123"}})
        machine.bitstream.assert_called_once()
        firmware["output"](2, 0)
        self.assertNotIn(2, firmware["led_frequencies"])

    def test_pico_firmware_spi_uses_mosi_pin_and_returns_miso_bytes(self):
        machine = Mock()
        machine.Pin.side_effect = lambda number, *args, **kwargs: Mock(number=number)
        machine.SoftSPI.return_value.write_readinto.side_effect = (
            lambda sent, received: received.__setitem__(slice(None), sent)
        )
        namespace = self.pico_firmware(machine)
        result = namespace["exchange"]("spi_transfer", {
            "GP2": {"data": [1, 16, 24], "mode": 0, "speed": 500_000},
            "GP3": None, "GP4": "clock", "GP5": "select",
        })
        self.assertEqual(result, {"GP3": [1, 16, 24]})
        self.assertEqual(machine.SoftSPI.call_args.kwargs["mosi"].number, 2)
        self.assertEqual(machine.SoftSPI.call_args.kwargs["miso"].number, 3)
        self.assertEqual(namespace["pin_modes"][3], "spi_miso")
        namespace["output"](3, 0)
        self.assertNotIn(3, namespace["pin_modes"])

    def test_pico_read_state_action_reports_mock_connection(self):
        self.manager.add_device("pico", "pico_interface", {"options": {"board_id": "test"}})
        state = self.manager.execute_action("pico", READ_STATE)["action_result"]
        self.assertEqual(state["board_id"], "test")
        self.assertTrue(state["connected"])
        self.assertTrue(state["simulated"])
        self.assertTrue(state["diagnostics_supported"])
        self.assertIn("digital_write", state["capabilities"])
        self.assertEqual(state["connection"], {"serial_path": "/dev/ttyACM0", "baud_rate": 115200})
        self.assertIn("Simulated", state["diagnostics"]["pin_status_note"])

    def test_pico_pin_monitor_tracks_remote_output_changes(self):
        self.manager.add_device("pico", "pico_interface", {})
        self.manager.add_device("led", "led", {"connection": {
            "interface_id": "pico", "terminals": {"SIGNAL": "GP2"},
        }})
        for action in ("on", "off"):
            self.manager.execute_action("led", action)
            snapshot = self.manager.pin_states("pico")
            self.assertEqual(snapshot["status"], "ready")
            self.assertTrue(snapshot["simulated"])
            self.assertEqual(snapshot["pins"]["GP2"]["level"], action == "on")

    def test_pico_pin_monitor_shows_dht_data_level(self):
        self.manager.add_device("pico", "pico_interface", {})
        pico = self.manager._devices["pico"]["object"]
        self.assertNotIn("GP15", self.manager.pin_states("pico")["pins"])

        self.assertEqual(pico.exchange("dht_read", {"GP15": "DHT11"}), {
            "GP15": {"temperature_c": 22.0, "humidity_percent": 50.0},
        })
        self.assertEqual(self.manager.pin_states("pico")["pins"]["GP15"], {
            "level": True, "source": "measured",
        })

    def test_pico_firmware_inspection_preserves_pin_configuration_and_events(self):
        machine = Mock()
        machine.unique_id.return_value = b"test"
        machine.freq.return_value = 125_000_000
        firmware = self.pico_firmware(machine)
        output = Mock()
        output.value.return_value = 1
        pwm = Mock()
        pwm.duty_u16.return_value = 32768
        source = Mock()
        source.value.return_value = 0
        edges = [True, False]
        firmware["outputs"][2] = output
        firmware["pwm_outputs"][3] = (pwm, 1000)
        firmware["buttons"][4] = [source, False, 0, False, edges]
        firmware["analog"][26] = [Mock(), 0.5, 0]
        dht_line = Mock()
        dht_line.value.side_effect = [1, 0]
        sample = {"temperature_c": 22, "humidity_percent": 50}
        firmware["dht_lines"][15] = dht_line
        firmware["dht_cache"][15] = ("DHT11", 50, sample)
        failed_dht_line = Mock()
        failed_dht_line.value.return_value = 0
        firmware["dht_lines"][16] = failed_dht_line
        with patch.object(firmware["gc"], "mem_free", return_value=1000, create=True), \
                patch.object(firmware["gc"], "mem_alloc", return_value=2000, create=True), \
                patch.object(firmware["time"], "ticks_ms", return_value=100, create=True), \
                patch.object(firmware["time"], "ticks_diff", side_effect=lambda now, then: now - then, create=True):
            self.assertNotIn("diagnostics", firmware["exchange"]("hello", {}))
            result = firmware["exchange"]("hello", {"inspect": True})["diagnostics"]
            firmware["TRANSPORT"] = "uart"
            uart = firmware["diagnostics"]()
        self.assertEqual(len(result["pins"]), 26)
        self.assertTrue(result["pins"]["GP2"]["level"])
        self.assertAlmostEqual(result["pins"]["GP3"]["duty_cycle"], 0.5, places=4)
        self.assertEqual(result["pins"]["GP4"]["pending_edges"], 2)
        self.assertEqual(edges, [True, False])
        self.assertEqual(result["pins"]["GP26"]["cached_normalized_value"], 0.5)
        self.assertIsNone(result["pins"]["GP5"]["level"])
        self.assertEqual(result["pins"]["GP15"], {
            "mode": "dht", "level": True, "source": "measured",
            "model": "DHT11", "cached_reading": sample, "sample_age_ms": 50,
        })
        self.assertFalse(uart["pins"]["GP15"]["level"])
        self.assertEqual(result["pins"]["GP16"], {"mode": "dht", "level": False, "source": "measured"})
        self.assertEqual(result["memory_free_bytes"], 1000)
        self.assertEqual(result["unique_id"], b"test".hex())
        machine.Pin.assert_called_once()  # Only the firmware's startup status LED.
        self.assertEqual(output.value.call_args_list, [call(), call()])
        self.assertEqual(source.value.call_args_list, [call(), call()])
        self.assertEqual(uart["pins"]["GP0"]["mode"], "transport_uart")
        self.assertEqual(uart["pins"]["GP1"]["mode"], "transport_uart")

    def test_pico_mqtt_inspection_does_not_expose_credentials(self):
        from backend.plugins.hardware_interfaces.pico_interface.plugin import Pico

        pico = Pico({"board_id": "test", "transport": "mqtt", "broker": "pi.local", "port": 1883,
                     "password": "private", "wifi_password": "private"}, Mock(mock=False))
        with patch.object(pico, "exchange", return_value={"capabilities": []}):
            state = pico.run(READ_STATE, {})
        self.assertEqual(state["connection"]["request_topic"], "pinpilot/pico/test/request")
        self.assertNotIn("private", str(state))
        self.assertFalse(state["diagnostics_supported"])
        self.assertIn("updated Pico firmware", state["diagnostics_note"])

    def test_pico_child_transaction_reports_disconnection_and_recovery(self):
        from backend.plugins.hardware_interfaces.pico_interface.plugin import Pico

        context = Mock(mock=False)
        pico = Pico({"board_id": "test", "transport": "serial", "serial_path": "/dev/ttyACM0"}, context)
        with patch.object(pico, "serial", side_effect=FileNotFoundError(2, "No such file or directory")):
            with self.assertRaisesRegex(ValueError, "/dev/ttyACM0"):
                pico.exchange("analog_read", {"GP26": None})
        self.assertFalse(context.publish_status.call_args.args[0]["available"])
        with patch.object(pico, "serial", return_value={"version": 1, "board": "test", "result": {"GP26": 0.5}}):
            self.assertEqual(pico.exchange("analog_read", {"GP26": None}), {"GP26": 0.5})
        context.publish_status.assert_called_with({"available": True, "error": None})

    def test_pico_usb_recovers_from_setup_error_and_partial_frames(self):
        import json
        import os
        import pty
        import select
        import termios
        from concurrent.futures import ThreadPoolExecutor

        from backend.plugins.hardware_interfaces.pico_interface.plugin import Pico

        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        context = Mock(mock=False)
        pico = Pico({"board_id": "test", "transport": "serial", "serial_path": os.ttyname(slave)}, context)
        self.addCleanup(pico.close)
        with patch.object(termios, "tcgetattr", side_effect=termios.error(5, "Input/output error")):
            state = pico.run(READ_STATE, {})
        self.assertFalse(state["connected"])
        self.assertIn("Input/output error", state["error"])
        self.assertIsNone(pico.fd)
        self.assertFalse(context.publish_status.call_args.args[0]["available"])

        def board_reply():
            pending = b'{"id":"interrupted'
            while pending.count(b"\n") < 2:
                self.assertTrue(select.select([master], [], [], 2)[0])
                pending += os.read(master, 4096)
            stale, packet, _ = pending.split(b"\n", 2)
            self.assertEqual(stale, b'{"id":"interrupted!')
            request = json.loads(packet)
            self.assertEqual(request["capability"], "hello")
            reply = {**request, "result": {"capabilities": ["digital_write"]}}
            os.write(master, b'{"id":"interrupted\n' + json.dumps(reply).encode() + b"\n")

        with ThreadPoolExecutor(max_workers=1) as pool:
            board = pool.submit(board_reply)
            state = pico.run(READ_STATE, {})
            self.assertTrue(state["connected"])
            self.assertEqual(state["capabilities"], ["digital_write"])
            self.assertFalse(state["diagnostics_supported"])
            board.result()

    def test_pico_firmware_usb_resynchronizes_after_an_interrupted_command(self):
        import json
        from io import BytesIO
        from types import SimpleNamespace

        class EndOfInput(Exception):
            pass

        machine = Mock()
        firmware = self.pico_firmware(machine)
        firmware["time"] = SimpleNamespace(ticks_ms=lambda: 0, ticks_diff=lambda now, then: now - then)
        hello = {"version": 1, "id": "hello", "board": "test", "capability": "hello", "values": {}}
        stale = {**hello, "id": "stale", "capability": "digital_write", "values": {"GP3": True}}
        data = (json.dumps(stale) + "!\n" + json.dumps(hello) + "\n").encode()
        source, sink = BytesIO(data), BytesIO()

        def poll(timeout):
            if source.tell() == len(data):
                raise EndOfInput
            return [(source, 1)]

        firmware["sys"] = SimpleNamespace(stdin=SimpleNamespace(buffer=source), stdout=SimpleNamespace(buffer=sink))
        firmware["select"] = SimpleNamespace(POLLIN=1, poll=lambda: SimpleNamespace(register=Mock(), poll=poll))
        with self.assertRaises(EndOfInput):
            firmware["serial"]()
        self.assertEqual(json.loads(sink.getvalue())["id"], "hello")
        machine.Pin.assert_called_once_with("LED", machine.Pin.OUT, value=0)

    def test_pico_status_led_shows_contact_activity_and_expiry(self):
        import json
        from types import SimpleNamespace

        machine = Mock()
        led = Mock()
        machine.Pin.side_effect = lambda number, *args, **kwargs: led if number == "LED" else Mock()
        firmware = self.pico_firmware(machine)
        clock = Mock(return_value=0)
        firmware["time"] = SimpleNamespace(ticks_ms=clock, ticks_diff=lambda now, then: now - then)
        request = {"version": 1, "id": "test-request", "board": "test", "capability": "hello", "values": {}}
        firmware["tick"]()
        clock.return_value = 120
        firmware["tick"]()
        self.assertIsNone(firmware["response"](json.dumps({**request, "board": "other"})))
        self.assertIn("result", json.loads(firmware["response"](json.dumps(request))))
        firmware["tick"]()
        request.update(capability="digital_write", values={"GP3": True})
        firmware["response"](json.dumps(request))
        firmware["tick"]()
        clock.return_value = 240
        firmware["tick"]()
        clock.return_value = 12120
        firmware["tick"]()
        self.assertEqual(led.value.call_args_list, [call(True), call(False), call(True), call(False), call(True), call(False)])

    def test_pico_installs_firmware_with_saved_interface_settings(self):
        from types import SimpleNamespace

        from backend.plugins.hardware_interfaces.pico_interface import plugin

        options = {
            "board_id": "garden", "transport": "mqtt", "firmware_usb_path": "/dev/ttyACM0",
            "broker": "pi.local", "port": 1883, "username": "pico", "password": "quote'\"\n",
            "wifi_ssid": "Garden Wi-Fi", "wifi_password": "test wireless",
        }
        pico = plugin.Pico(options, Mock(mock=False))
        with patch("serial.tools.list_ports.comports", return_value=[
            SimpleNamespace(device="/dev/ttyACM0", vid=0x2E8A, pid=0x0005),
        ]), patch.object(plugin.subprocess, "run") as upload:
            def inspect(command, **kwargs):
                settings_file = Path(command[command.index("cp") + 1])
                settings = {}
                exec(settings_file.read_text(), settings)
                self.assertEqual({key: value for key, value in settings.items() if key != "__builtins__"}, {
                    "BOARD_ID": "garden", "TRANSPORT": "mqtt", "MQTT_HOST": "pi.local", "MQTT_PORT": 1883,
                    "MQTT_USERNAME": b"pico", "MQTT_PASSWORD": options["password"].encode(),
                    "WIFI_SSID": "Garden Wi-Fi", "WIFI_PASSWORD": options["wifi_password"],
                })
                self.assertEqual(command[3:5], ["connect", "/dev/ttyACM0"])
                self.assertIn(str(KINDS["pico_interface"].root / "downloads" / "main.py"), command)
                self.assertEqual(command[-1], "reset")
                self.assertNotIn(options["password"], command)
                self.assertEqual(kwargs["stdout"], plugin.subprocess.DEVNULL)

            upload.side_effect = inspect
            pico.run("install_firmware", {})
        upload.assert_called_once()
        self.assertEqual(plugin.firmware_settings({"board_id": "usb", "transport": "serial"}),
                         "BOARD_ID = 'usb'\nTRANSPORT = 'usb'\n")

    def pico_firmware(self, machine):
        import ast
        import sys
        from types import SimpleNamespace

        source = KINDS["pico_interface"].root / "downloads" / "main.py"
        firmware = ast.parse(source.read_text())
        firmware.body.pop()  # The last statement starts the board's transport loop.
        namespace = {}
        with patch.dict(sys.modules, {"machine": machine, "settings": SimpleNamespace(BOARD_ID="test", TRANSPORT="usb")}):
            exec(compile(firmware, str(source), "exec"), namespace)
        return namespace

    def test_extended_pico_capabilities(self):
        from backend.plugins.hardware_interfaces.pico_interface.plugin import Pico
        from backend.plugins.sdk import Context, HardwareProtocols

        pico = Pico({"board_id": "test"}, Mock(mock=True))
        cases = [
            ("uart_transfer", {"GP4": {"baudrate": 9600, "data": [1, 2], "length": 2}, "GP5": None}, {"GP5": [1, 2]}),
            ("onewire_transfer", {"GP6": {"length": 2}}, {"GP6": [0, 0]}),
            ("tone_write", {"GP7": {"frequency": 440, "duty": 0.5}}, None),
            ("stepper_write", {"GP8": {"steps": 10, "direction": 1, "frequency": 1000}, "GP9": None}, None),
            ("encoder_read", {"GP10": {}, "GP11": None}, {"GP10": 0}),
            ("frequency_read", {"GP12": {}}, {"GP12": 0}),
            ("ir_send", {"GP13": {"durations_us": [9000, 4500, 560]}}, None),
        ]
        capabilities = pico.exchange("hello", {})["capabilities"]
        for capability, values, expected in cases:
            self.assertIn(capability, capabilities)
            self.assertEqual(pico.exchange(capability, values), expected)
            pins = {key: int(key[2:]) for key in values}
            local = HardwareProtocols(Context("local", list(pins.values()), [], True, Mock(), Mock()), pins)
            self.assertEqual(local.exchange(capability, values), expected)
        with self.assertRaises(ValueError):
            pico.exchange("stepper_write", {"GP8": {"steps": 1000, "direction": 1, "frequency": 100}, "GP9": None})

    def test_native_onewire_reset_write_read_transaction(self):
        import struct
        from backend.plugins.runtime.hardware_protocols import one_wire

        def reply(opcode, data=b""):
            command = struct.pack("=BBH", opcode, 0, len(data)) + data
            message = struct.pack("=BBHII", 4, 0, len(command), 1, 0) + command
            connector = struct.pack("=IIIIHH", 3, 1, 1, 2, len(message), 0) + message
            return struct.pack("=IHHII", 16 + len(connector), 3, 0, 1, 0) + connector, (0, 0)

        with patch("backend.plugins.runtime.hardware_protocols.socket.socket") as factory:
            channel = factory.return_value.__enter__.return_value
            channel.getsockname.return_value = (42, 0)
            channel.recvfrom.side_effect = [reply(5), reply(1), reply(0, b"\x12\x34"), reply(0)]
            result = one_wire("/sys/bus/w1/devices/w1_bus_master1", {"data": [0xCC], "length": 2})
            self.assertEqual(result, [0x12, 0x34])
            packet, address = channel.sendto.call_args.args
            self.assertEqual(address, (0, 0))
            self.assertEqual(packet[48:], b"\x05\x00\x00\x00\x01\x00\x01\x00\xCC\x00\x00\x02\x00\x00\x00")

    def test_analog_interface_ports_support_independent_workflow_thresholds(self):
        from fastapi import BackgroundTasks
        from backend.automation.models import Draft, Publish
        from backend.automation.timed_triggers import TimedTriggers
        from backend.automation.workflows import Workflows
        from backend.storage.db import initialize_database

        hardware = self.manager
        hardware.add_device("local", "pico_interface", {"options": {
            "serial_path": "/dev/ttyACM1", "monitor_analog": ["GP26"],
        }})
        sample = hardware.execute_action("local", "check_connection")
        hardware.add_device("pico", "pico_interface", {"options": {"monitor_analog": ["GP26", "GP28"]}})
        pico = hardware.execute_action("pico", "check_connection")
        self.assertEqual(pico["ports"], {"GP26": 0.0, "GP28": 0.0})
        self.assertEqual({field["name"] for field in pico["configured_outputs"]}, {"GP26", "GP28"})
        with self.assertRaisesRegex(ValueError, "distinct"):
            hardware.add_device("other", "pico_interface", {"options": {"monitor_analog": ["GP26", "GP26"]}})

        workflows = Workflows(hardware.definition, None, Mock())
        with tempfile.TemporaryDirectory() as directory, patch.dict(
            "os.environ", {"PINPILOT_DB_PATH": str(Path(directory) / "test.db")},
        ):
            initialize_database()

            def threshold(device, port, value, reset, seconds=0, cadence=1):
                draft = Draft.model_validate({"name": f"{device} {port} above {value}", "steps": [
                    {"id": "start", "kind": "trigger", "device_id": device, "capability": "__threshold",
                     "inputs": {"port": port, "direction": "above", "value": value, "reset": reset,
                                "seconds": seconds, "sample_seconds": cadence}},
                    {"id": "finish", "kind": "fields", "after": "start", "inputs": {"matched": True}},
                ]})
                ident = workflows.create(draft)["id"]
                workflows.publish(ident, Publish(revision=1), BackgroundTasks())
                return ident

            low = threshold("local", "GP26", 0.2, 0.1)
            high = threshold("local", "GP26", 0.7, 0.6, seconds=2, cadence=3)
            remote = threshold("pico", "GP28", 0.4, 0.3)
            triggers = TimedTriggers()
            self.assertEqual(triggers.measurement_devices()[0], {"local": 1, "pico": 1})

            def readings(at, value, remote_value=0):
                local_state = {**sample, "reading_at": at, "ports": {"GP26": value}}
                pico_state = {**pico, "reading_at": at, "ports": {**pico["ports"], "GP28": remote_value}}
                return {row["id"]: payload for row, payload in triggers.sensor_events([local_state, pico_state], at)}

            self.assertEqual(set(readings(1, 0.3)), {low})
            self.assertEqual(readings(2, 0.8), {})
            self.assertEqual(set(readings(3, 0.8, 0.5)), {remote})
            self.assertEqual(set(readings(4, 0.8, 0.5)), {high})
            self.assertEqual(readings(5, 0.05, 0.2), {})
            self.assertEqual(set(readings(6, 0.3, 0.5)), {low, remote})

    def test_move_register_under_pico_with_attached_led(self):
        hardware = self.manager
        hardware.add_device("register", "shift_register_74hc595", {"pins": [17, 22, 27]})
        hardware.add_device("pico", "pico_interface", {})
        hardware.add_device("test_led", "led", {"connection": {
            "interface_id": "register", "terminals": {"SIGNAL": "Q2"},
        }})
        hardware.add_device("register", "shift_register_74hc595", {"connection": {
            "interface_id": "pico", "terminals": {"SER": "GP2", "SRCLK": "GP3", "RCLK": "GP4"},
        }})
        self.assertEqual(hardware.execute_action("test_led", "on")["ports"], {"value": 1.0})
        snapshot = hardware.pin_states("register")
        self.assertEqual(snapshot["source"], "commanded")
        self.assertEqual(snapshot["pins"], {f"Q{i}": {"level": i == 2} for i in range(8)})
        # A disconnected parent invalidates a stacked interface's live view.
        with patch.dict(hardware._devices["pico"]["object"].status, {"available": False}):
            self.assertEqual(hardware.pin_states("register")["status"], "unavailable")
        with self.assertRaisesRegex(ValueError, "already assigned"):
            hardware.add_device("other", "led", {"connection": {
                "interface_id": "pico", "terminals": {"SIGNAL": "GP2"},
            }})
        with self.assertRaisesRegex(ValueError, "cycle"):
            hardware.add_device("pico", "shift_register_74hc595", {"connection": {
                "interface_id": "register", "terminals": {"SER": "Q0", "SRCLK": "Q1", "RCLK": "Q3"},
            }})
        with self.assertRaisesRegex(ValueError, "Disconnect attached"):
            hardware.remove("register")
        hardware.add_device("register", "shift_register_74hc595", {"pins": [17, 22, 27]})
        self.assertEqual(hardware.execute_action("test_led", "off")["ports"], {"value": 0.0})
        self.assertEqual(hardware.pin_states("register")["pins"], {f"Q{i}": {"level": False} for i in range(8)})
