"""Verify installation of the release archives in a disposable mock host."""
import json
import os
import zipfile
from pathlib import Path
import tempfile


def run(root):
    os.environ.update(PINPILOT_GPIO_MODE="mock", PINPILOT_DB_PATH=str(root / "test.db"),
                      PINPILOT_PLUGIN_DIR=str(root / "plugins"), PINPILOT_SECRET_FILE=str(root / "secret"))
    os.environ.pop("PINPILOT_MQTT_HOST", None)
    from backend.plugins import bundled, package_directory, check_package, v2

    installed = set()
    inventory = bundled.inventory()
    for archive in sorted(Path("dist").glob("*.pinpilot.zip")):
        with zipfile.ZipFile(archive) as bundle:
            metadata = json.loads(bundle.read("plugin.json"))
        if metadata.get("bundled_update"):
            ident = metadata["plugin_id"]
            if ident not in inventory:
                raise ValueError(f"{ident} is not bundled with PinPilot")
            package = v2.install(bundled.state_directory(), archive.read_bytes(), check_package, builtin=True)
        else:
            package = v2.install(package_directory(), archive.read_bytes(), check_package)
            installed.update(package.devices)
        v2.register(package)
    expected = {
        "buzzer", "dht22", "distance", "infrared_receiver", "lcd1602_pcf8574",
        "led_bar_graph", "led_board", "led_char_display", "light_sensor", "mpu6050", "neopixel",
        "pir", "rc522", "relay", "rotary_encoder", "rotary_potentiometer", "servo",
        "home_assistant", "dc_motor", "l293d_interface", "mcp3008_interface", "pca9685_interface", "uln2003_interface",
        "unipolar_stepper", "bluetooth_le", "email_client", "ftp", "network_monitor", "serial_usb",
        "ssh", "telegram_bot",
    }
    if expected != installed:
        raise RuntimeError(f"Missing devices: {expected - installed}, unexpected: {installed - expected}")
    print(f"Installed and started workers for {len(installed)} add-on device kinds")



if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run(Path(folder))
