"""Verify installation of the release archives in a disposable mock host."""

import json
import os
from pathlib import Path
import tempfile
import zipfile


def run(root):
    os.environ.update(PINPILOT_GPIO_MODE="mock", PINPILOT_DB_PATH=str(root / "test.db"),
                      PINPILOT_PLUGIN_DIR=str(root / "plugins"), PINPILOT_SECRET_FILE=str(root / "secret"))
    os.environ.pop("PINPILOT_MQTT_HOST", None)
    from backend.plugins import bundled, package_directory, check_package, v2

    expected = {}
    for manifest in sorted(Path("plugins").glob("*/*/plugin.json")):
        metadata = json.loads(manifest.read_text())
        expected[metadata["plugin_id"]] = (bool(metadata.get("bundled_update")),
                                           set(device["kind"] for device in metadata["devices"]))
    if not expected:
        raise RuntimeError("No source plugin manifests found")

    installed = {}
    inventory = bundled.inventory()
    for archive in sorted(Path("dist").glob("*.pinpilot.zip")):
        data = archive.read_bytes()
        with zipfile.ZipFile(archive) as bundle:
            metadata = json.loads(bundle.read("plugin.json"))
        ident = metadata["plugin_id"]
        if ident in installed:
            raise RuntimeError(f"Multiple release archives for {ident}")
        bundled_update = bool(metadata.get("bundled_update"))
        if bundled_update:
            if ident not in inventory:
                raise ValueError(f"{ident} is not bundled with PinPilot")
            package = v2.install(bundled.state_directory(), data, check_package, builtin=True)
        else:
            package = v2.install(package_directory(), data, check_package)
        v2.register(package)
        installed[package.id] = (bundled_update, set(package.devices))

    missing = expected.keys() - installed.keys()
    unexpected = installed.keys() - expected.keys()
    mismatched = {ident for ident in expected.keys() & installed.keys()
                  if expected[ident] != installed[ident]}
    if missing or unexpected or mismatched:
        raise RuntimeError(f"Missing packages: {sorted(missing)}, unexpected packages: {sorted(unexpected)}, "
                           f"mismatched device kinds or update status: {sorted(mismatched)}")
    print(f"Installed and started workers for {len(installed)} plugin packages")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run(Path(folder))
