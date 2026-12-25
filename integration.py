"""Install the built packages into a disposable host and exercise mock devices."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def run(root):
    os.environ.update(PINPILOT_GPIO_MODE="mock", PINPILOT_DB_PATH=str(root / "test.db"),
                      PINPILOT_PLUGIN_DIR=str(root / "plugins"), PINPILOT_SECRET_FILE=str(root / "secret"))
    os.environ.pop("PINPILOT_MQTT_HOST", None)
    from backend.plugins import package_directory, check_package, v2

    for archive in sorted(Path("dist").glob("*.pinpilot.zip")):
        package = v2.install(package_directory(), archive.read_bytes(), check_package)
        v2.register(package)
    missing = {"dht22", "distance", "mcp3008", "pir"} - v2.KINDS.keys()
    if missing:
        raise RuntimeError(f"Missing devices: {missing}")
    tests = [
        "test_hardware.MotionSensorTests",
        "plugins.test_interfaces.HardwareInterfaceTests.test_dht_over_pico",
        "plugins.test_interfaces.HardwareInterfaceTests.test_stock_devices_use_pico_and_keep_their_actions",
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
