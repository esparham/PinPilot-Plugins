from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock

from backend.plugins.hardware_interfaces.pico_interface import broker, firmware_settings, linux_broker, setup


def port(name, vid=0x2E8A):
    return SimpleNamespace(device=name, vid=vid, pid=5, description="MicroPython")


class PicoSetupTests(unittest.TestCase):
    def setUp(self):
        self.options = dict(transport="mqtt", board_id="test", broker="192.168.1.4", port=1883,
                            username="user", password="broker-test", wifi_ssid="lab", wifi_password="wifi-test")
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    @patch.object(setup.list_ports, "comports")
    @patch("platform.system")
    def test_select(self, system, comports):
        system.return_value = "Linux"
        comports.return_value = [port("/dev/ttyACM0"), port("/dev/ttyACM1", 1)]
        with patch.object(setup, "glob", return_value=["/dev/serial/by-id/pico"]), patch(
                "os.path.realpath", side_effect=lambda p: p.replace("/dev/serial/by-id/pico", "/dev/ttyACM0")):
            self.assertEqual(setup.ports(), ["/dev/serial/by-id/pico"])
            self.assertEqual(setup.select_port(""), "/dev/ttyACM0")
            with self.assertRaisesRegex(setup.Failure, "absolute"):
                setup.select_port("ttyACM0")
        system.return_value = "Darwin"
        comports.return_value = [port("/dev/tty.usbmodem12")]
        self.assertEqual(setup.select_port(""), "/dev/cu.usbmodem12")
        system.return_value = "Windows"
        comports.return_value = [port("COM10"), port("COM3", 42)]
        self.assertEqual(setup.select_port("com10"), "COM10")

    def test_sync_and_accounts(self):
        env = self.root / ".env"
        env.write_text("KEEP=1\nexport PINPILOT_MQTT_USERNAME=old\n")
        setup.sync_env(env, self.options)
        setup.sync_env(env, self.options)
        self.assertIn("KEEP=1", env.read_text())
        self.assertEqual(env.read_text().count("PINPILOT_MQTT_USERNAME="), 1)
        self.assertIn("old", (self.root / ".env.bak").read_text())
        passwd = self.root / "passwd"
        passwd.write_bytes(b"other:hash\nuser:old\n")
        for _ in range(2):
            linux_broker.merge_account(passwd, b"user:hash")
        self.assertEqual(passwd.read_bytes(), b"other:hash\nuser:hash\n")

    @patch.object(broker, "run")
    @patch.object(broker, "brew_paths")
    @patch.object(broker, "hash_account", return_value=b"user:hash")
    def test_mac(self, hashed, paths, run):
        paths.return_value = self.root, "mosquitto_passwd"
        conf = self.root / "mosquitto.conf"
        conf.write_text("# existing\n")
        for _ in range(2):
            broker.homebrew("user", "private")
        self.assertEqual(conf.read_text().count("listener 1883"), 1)
        self.assertIn("# existing", conf.read_text())
        run.assert_called_with("brew", "services", "restart", "mosquitto")

    @patch.object(broker, "run", return_value=b"")
    @patch("platform.system", return_value="Windows")
    @patch("shutil.which", side_effect=lambda name: name if name == "docker" else None)
    def test_windows(self, which, system, run):
        info = broker.detect()
        self.assertFalse(info["firewall"])
        broker.container(info["adapter"], "user", "private")
        self.assertIn("1883:1883", run.call_args.args)
        for call in run.call_args_list:
            self.assertNotIn("private", str(call.args))
        run.return_value = b"pinpilot-mosquitto\n"
        broker.container("docker", "user", "private")
        run.assert_called_with("docker", "restart", "pinpilot-mosquitto")

    @patch("socket.create_connection")
    @patch("socket.socket")
    def test_linux(self, sock, connect):
        channel = sock.return_value.__enter__.return_value
        channel.makefile.return_value.__enter__.return_value.readline.return_value = b"OK\n"
        broker.configure("systemd", "user", "private", "192.168.1.4")
        channel.connect.assert_called_with(broker.HELPER)
        connect.assert_called_with(("192.168.1.4", 1883), timeout=1)

    def simulate(self, result, diagnostics=False, probe=b"PP_MICRO PP_WLAN"):
        events = []
        calls = []

        def run(args, **kw):
            calls.append(args)
            output = b""
            if "mip" in args:
                raise subprocess.TimeoutExpired(args, 45)
            if args[-1] == setup.PROBE:
                output = probe
            if args[-1] == setup.VERIFY:
                output = result
            if "PP_LIB" in args[-1]:
                output = b"PP_LIB"
            if ":/settings.py" in args:
                Path(args[-1]).write_text(firmware_settings(self.options))
            if ":/main.py" in args:
                Path(args[-1]).write_bytes(setup.MAIN.read_bytes())
            return Mock(stdout=output, returncode=0)

        with patch.object(setup, "ports", return_value=["/dev/ttyACM0"]), patch.object(
                setup, "check_monitor"), patch.object(setup, "journal"), patch.object(setup, "subscription"), patch(
                "subprocess.run", side_effect=run), patch("time.sleep"):
            setup.setup_pico_mqtt(self.options, events.append, diagnostics=diagnostics)
        for secret in ("broker-test", "wifi-test"):
            self.assertNotIn(secret, str(events) + str(calls))
        return events, calls

    def test_usb_offline(self):
        events, calls = self.simulate(b"PP_WIFI 3 PP_CONNACK PP_SUBACK")
        self.assertEqual(events[-1], "done")
        self.assertEqual(sum("mip" in c for c in calls), 2)
        self.assertTrue(any(":/lib/umqtt/simple.py" in c for c in calls))
        self.assertEqual(calls[-1][-1], "reset")

    def test_diagnostics(self):
        for result, code in [(b"PP_WIFI -2", "ssid"), (b"PP_WIFI -3", "wifiAuth"), (b"PP_WIFI 3", "mqtt")]:
            events, calls = self.simulate(result, True)
            self.assertEqual(events[-1], "error:" + code)
            self.assertFalse(any("mip" in c or ":/.pinpilot-main.py" in c for c in calls))
        self.assertEqual(self.simulate(b"", probe=b"PP_MICRO")[0][-1], "error:uf2")
        self.options["broker"] = "127.0.0.1"
        self.assertEqual(self.simulate(b"")[0][-1], "error:lan")


class PicoApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_plain_save_cannot_skip_firmware_change(self):
        from fastapi import HTTPException
        from backend.api import devices

        payload = devices.DeviceConfig(name="Pico", kind="pico_interface", options={"board_id": "office"})
        row = {"kind": "pico_interface", "config_json": '{"options":{"board_id":"bedroom"}}'}
        package = devices.v2.KINDS["pico_interface"]
        with patch.object(devices.service.manager, "mock", False), patch.object(devices, "connect") as db, \
                patch.object(devices, "checked_device_name", return_value="Pico"), \
                patch.object(devices.service, "get_setting", return_value=None), \
                patch.object(package, "resolve", return_value=({"transport": "serial", "board_id": "office"}, None, [])):
            db.return_value.execute.return_value.fetchone.return_value = row
            with self.assertRaises(HTTPException) as error:
                await devices.update_device("test", payload)
            self.assertEqual(error.exception.status_code, 409)
            self.assertIn("firmware", error.exception.detail)


    async def test_saved_settings_stream(self):
        import json
        from backend.api import devices

        record = {"kind": "pico_interface", "config_json": json.dumps({"options": {"transport": "mqtt", "password": "private"}})}

        def fake_setup(options, emit, **flags):
            self.assertEqual(options["password"], "private")
            self.assertTrue(flags["diagnostics"])
            emit("preflight")
            emit("done")

        with patch.object(devices.service.manager, "mock", False), patch.object(devices, "connect") as db, \
                patch.object(devices.service, "set_setting") as store, patch.object(setup, "setup_pico_mqtt", fake_setup):
            db.return_value.execute.return_value.fetchone.return_value = record
            response = await devices.provision_pico("test", diagnostics=True)
            self.assertEqual([line async for line in response.body_iterator], ["preflight\n", "done\n"])
            store.assert_called_once()
            self.assertNotIn("private", str(store.call_args))


class LocalBrokerTests(unittest.TestCase):
    def test_password_rotation_preserves_other_users(self):
        import os
        import shutil
        import socket
        import threading
        import time

        import paho.mqtt.client as mqtt

        if not (shutil.which("mosquitto") and shutil.which("mosquitto_passwd")):
            self.skipTest("Local Mosquitto tools unavailable")

        config_parent = os.environ.get("PINPILOT_MOSQUITTO_TEST_DIR")
        with tempfile.TemporaryDirectory(dir=config_parent, prefix="pinpilot-mqtt-") as folder:
            passwd = Path(folder) / "passwd"
            for name, password in (("other", "other-demo"), ("pico", "old-demo"), ("pico", "new:demo")):
                line = linux_broker.hash_account("mosquitto_passwd", name, password)
                linux_broker.merge_account(passwd, line)
            self.assertEqual(len(passwd.read_bytes().splitlines()), 2)
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            conf = Path(folder) / "mosquitto.conf"
            conf.write_text(f"listener {port} 127.0.0.1\nallow_anonymous false\npassword_file {passwd}\n")
            broker_log = self.enterContext(tempfile.TemporaryFile(mode="w+t", encoding="utf-8", errors="replace"))
            process = subprocess.Popen(["mosquitto", "-c", str(conf)], stdout=broker_log,
                                       stderr=subprocess.STDOUT)
            try:
                for _ in range(50):
                    if process.poll() is not None:
                        break
                    try:
                        with socket.create_connection(("127.0.0.1", port), timeout=.2):
                            break
                    except OSError:
                        time.sleep(.05)
                else:
                    broker_log.seek(0)
                    self.fail(f"Mosquitto did not accept connections:\n{broker_log.read()}")
                if process.poll() is not None:
                    broker_log.seek(0)
                    self.fail(f"Mosquitto exited with status {process.returncode}:\n{broker_log.read()}")
                for name, password, expected in (("other", "other-demo", True), ("pico", "old-demo", False),
                                                 ("pico", "new:demo", True)):
                    ready = threading.Event()
                    result = []

                    def connected(client, context, flags, reason, properties):
                        if reason.is_failure:
                            result.append(False)
                            ready.set()
                        else:
                            client.subscribe("pinpilot/pico/check/request")

                    def subscribed(client, context, mid, reasons, properties):
                        result.append(not reasons[0].is_failure)
                        ready.set()

                    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
                    client.username_pw_set(name, password)
                    client.on_connect = connected
                    client.on_subscribe = subscribed
                    client.connect("127.0.0.1", port)
                    client.loop_start()
                    try:
                        self.assertTrue(ready.wait(4))
                        self.assertEqual(result, [expected])
                    finally:
                        client.disconnect()
                        client.loop_stop()
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()


class BrokerInstallerTests(unittest.TestCase):
    def test_fixed_packages_only(self):
        with patch.object(linux_broker, "installed", return_value=False), patch("subprocess.run") as run:
            linux_broker.install_tools()
            self.assertEqual(run.call_args_list[0].args[0], ["/usr/bin/apt-get", "update"])
            self.assertEqual(run.call_args.args[0], ["/usr/bin/apt-get", "install", "-y", "--no-remove",
                                                      "mosquitto", "mosquitto-clients", "iproute2"])
            self.assertEqual(run.call_args.kwargs["stdin"], subprocess.DEVNULL)
        with patch.object(linux_broker, "installed", return_value=True), patch("subprocess.run") as run:
            linux_broker.install_tools()
            run.assert_not_called()

    def test_install_endpoint(self):
        from fastapi import HTTPException
        from backend.api import devices

        with patch.object(devices.service.manager, "mock", True), patch.object(broker, "linux_request") as request:
            with self.assertRaises(HTTPException):
                devices.install_pico_broker()
            request.assert_not_called()
        with patch.object(devices.service.manager, "mock", False), patch.object(broker, "linux_request") as request, \
                patch.object(broker, "detect") as detect, patch.object(broker, "installed", return_value=True):
            detect.return_value = {"canInstall": True}
            self.assertEqual(devices.install_pico_broker(), {"ready": True})
            request.assert_called_once_with("install")
            detect.return_value = {"helper": True}
            self.assertEqual(devices.install_pico_broker(), {"ready": True})
            detect.return_value = {}
            with self.assertRaises(HTTPException):
                devices.install_pico_broker()
            request.assert_called_once()


class PicoFirmwareTests(unittest.TestCase):
    def test_only_uploaded_content_requires_update(self):
        from backend.plugins.hardware_interfaces.pico_interface import firmware

        options = dict(transport="mqtt", board_id="test", broker="192.168.1.4", port=1883,
                       username="user", password="broker-test", wifi_ssid="lab", wifi_password="wifi-test")
        with patch.object(firmware, "secret_key", return_value=b"test-only"):
            stamp = firmware.fingerprint("id", options)
            self.assertEqual(firmware.status("id", options, None), "unknown")
            self.assertEqual(firmware.status("id", options, "pending"), "required")
            for key, value in options.items():
                changed = dict(options, **{key: 1884 if key == "port" else str(value) + "2"})
                self.assertEqual(firmware.status("id", changed, stamp), "required", key)
            host_only = dict(options, tls=True, monitor_gpio="GP1", firmware_usb_path="/dev/ttyACM4")
            self.assertEqual(firmware.status("id", host_only, stamp), "current")
            serial = dict(options, transport="serial")
            usb_stamp = firmware.fingerprint("id", serial)
            self.assertEqual(firmware.status("id", dict(serial, password="changed"), usb_stamp), "current")
            with patch.object(firmware, "MAIN") as main:
                main.read_bytes.return_value = b"updated main"
                self.assertEqual(firmware.status("id", options, stamp), "required")
