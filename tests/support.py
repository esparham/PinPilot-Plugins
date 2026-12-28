"""Source package and disposable mock-host fixtures for the official suites."""
from contextlib import contextmanager, ExitStack
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
HOST = Path(os.environ.get("PINPILOT_HOST", ROOT.parent / "PinPilot")).resolve()


@contextmanager
def test_environment():
    if not (HOST / "backend/plugins").is_dir():
        raise SystemExit("Set PINPILOT_HOST to your PinPilot source checkout.")
    with tempfile.TemporaryDirectory(prefix="pinpilot-addon-tests-") as directory:
        state = Path(directory)
        with patch.dict(os.environ, {
            "PINPILOT_GPIO_MODE": "mock",
            "PINPILOT_DB_PATH": str(state / "pinpilot.db"),
            "PINPILOT_PLUGIN_DIR": str(state / "plugins"),
            "PINPILOT_SECRET_FILE": str(state / "secret.key"),
            "PINPILOT_SECRET_KEY": "test-only",
        }):
            os.environ.pop("PINPILOT_MQTT_HOST", None)
            sys.path.insert(0, str(HOST))
            try:
                from backend.plugins import refresh_plugins, v2

                with ExitStack() as cleanup:
                    fixture = v2.Package(HOST / "docs/examples/gpio_reference")
                    v2.register(fixture)
                    cleanup.callback(fixture.close)
                    for manifest in sorted((ROOT / "plugins").glob("*/*/plugin.json")):
                        metadata = json.loads(manifest.read_text())
                        if metadata.get("bundled_update"):
                            continue
                        package = v2.Package(manifest.parent)
                        v2.register(package)
                        cleanup.callback(package.close)
                    refresh_plugins()
                    yield
            finally:
                sys.path.remove(str(HOST))


def driver(kind):
    from backend.plugins.v2 import KINDS

    package = KINDS[kind]
    spec = spec_from_file_location(kind, package.root / package.metadata["entry"])
    module = module_from_spec(spec)
    with patch.object(sys, "path", [str(package.root), *sys.path]):
        spec.loader.exec_module(module)
    return module


def compile_panel(source, destination):
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns(
        "tests", "__pycache__", "node_modules", ".venv",
    ))
    subprocess.run(
        ["node", str(HOST / "frontend/app/plugin-ui/panels.mjs"), str(destination)],
        check=True, stdout=subprocess.DEVNULL,
    )


def run_panel_test(script, package):
    if package.is_relative_to(ROOT / "bundled"):
        source = HOST / "backend/plugins" / package.relative_to(ROOT / "bundled")
    else:
        source = package
    with tempfile.TemporaryDirectory(prefix="pinpilot-plugin-panel-") as directory:
        destination = Path(directory) / package.name
        compile_panel(source, destination)
        result = subprocess.run(
            ["node", str(script), str(destination), str(HOST)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
        )
        if result.returncode:
            raise AssertionError(f"{package.name} browser tests exited with {result.returncode}:\n{result.stdout}")
        print(result.stdout, end="", flush=True)
