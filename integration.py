"""Install the built packages into a disposable host and exercise mock devices."""
import json
import os
import zipfile
from pathlib import Path
import subprocess
import sys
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
        "dc_motor", "l293d_interface", "mcp3008_interface", "pca9685_interface", "uln2003_interface",
        "unipolar_stepper", "bluetooth_le", "email_client", "ftp", "network_monitor", "serial_usb",
        "ssh", "telegram_bot",
    }
    if expected != installed:
        raise RuntimeError(f"Missing devices: {expected - installed}, unexpected: {installed - expected}")
    tests = [
        "test_hardware.MotionSensorTests",
        "test_hardware.MPU6050Tests",
        "test_hardware.RC522Tests",
        "plugins.test_interfaces",
        "plugins.test_email_client",
        "plugins.test_ftp",
        "plugins.test_monitor_sources",
        "plugins.test_telegram_bot",
        "plugins.test_infrared_receiver",
        "test_roadmap.RoadmapTests.test_analog_interfaces_publish_threshold_ports_and_keep_pico_sampling",
        "test_roadmap.RoadmapTests.test_rc522_polls_and_triggers_once_per_tag_presentation",
        "test_roadmap.RoadmapTests.test_rc522_block_actions_validate_target_and_skip_sector_trailers",
        "plugins.test_v2.PluginV2Tests.test_mpu6050_publishes_mock_readings_and_shares_i2c_pins_by_address",
        "plugins.test_v2.PluginV2Tests.test_mpu6050_completed_read_sends_zero_acceleration_to_result_viewer",
        "plugins.test_v2.PluginV2Tests.test_infrared_code_reaches_result_viewer_in_draft_and_live_runs",
        "plugins.test_v2.PluginV2Tests.test_device_status_uses_a_declared_output_and_is_exposed_to_the_ui",
        "plugins.test_v2.PluginV2Tests.test_device_status_can_select_multiple_outputs_in_display_order",
        "plugins.test_v2.PluginV2Tests.test_motion_trigger_draft_uses_the_last_matching_sensor_event",
        "plugins.test_v2.PluginV2Tests.test_official_sensors",
        "test_roadmap.RoadmapTests.test_hardware_samples_without_a_workflow_and_shares_reads_with_thresholds",
    ]
    subprocess.run([sys.executable, "-m", "unittest", "-v", *("backend.tests." + t for t in tests)], check=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run(Path(folder))
