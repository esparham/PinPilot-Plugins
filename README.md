# PinPilot Plugins

Official add-ons for [PinPilot](https://github.com/esparham/PinPilot), the self-hosted automation workspace for Raspberry Pi and Linux. Add a sensor, hardware interface, or data source and use its actions and outputs in a workflow.

[Browse releases](https://github.com/esparham/PinPilot-Plugins/releases/latest) · [Plugin guide](https://github.com/esparham/PinPilot/blob/main/frontend/app/help/en/plugins.md) · [Author a plugin](https://github.com/esparham/PinPilot/blob/main/vscode-extension/README.md)

## Install a plugin

1. Open PinPilot and select **Plugins → Marketplace**. Choose **Available to install** to filter the catalog.
2. Select **Install** and confirm. Check **Requires PinPilot** if an entry is marked **Incompatible**. PinPilot verifies the signed catalog and package digest for Marketplace installs.
3. Open **Hardware** or **Data sources** to configure a device. Your service account needs access to its host drivers or peripherals. Installation may also need PyPI access for Python dependencies.

For a manual install, download a `.pinpilot.zip` from the [latest release](https://github.com/esparham/PinPilot-Plugins/releases/latest) and upload it under **Plugins → Installed → Install a plugin file**. Packages run with the PinPilot service account's permissions.

Use **Plugins → Updates** for newer compatible packages. Disconnect affected devices before updating a plugin. If an older PinPilot installation already has devices that used an add-on while it was bundled, install that add-on and restart the service to load the saved devices.

## Available plugins

Browse the package directories below for the source inventory. For versions you can install, use PinPilot Marketplace or [browse releases](https://github.com/esparham/PinPilot-Plugins/releases/latest).

| Category | Examples |
| --- | --- |
| [Hardware](plugins/hardware/) | Addressable LEDs, buzzer, DHT11/DHT22 temperature and humidity sensor, HC-SR04 distance sensor, infrared receiver, LCD1602, LED bar graph, LED board, light sensor, MPU6050, PIR motion sensor, RC522, relay, rotary encoder, rotary potentiometer, servo (position and angle), seven-segment display |
| [Hardware interfaces](plugins/hardware_interfaces/) | L293D motor driver, MCP3008 analog-to-digital converter, PCA9685 PWM controller, ULN2003 stepper motor driver |
| [Data sources](plugins/data_sources/) | Bluetooth LE, Email Client, FTP, Network Monitor, Serial / USB, SSH, Telegram Bot |

For board setup and compatible peripherals, see the [hardware interface guide](https://github.com/esparham/PinPilot/blob/main/docs/HARDWARE_INTERFACES.md). PinPilot itself provides the Pico and 74HC595 interfaces.

## Develop a plugin

Open a package folder in the [PinPilot extension for VS Code](https://github.com/esparham/PinPilot/blob/main/vscode-extension/README.md), or put a new package under `plugins/<category>/<name>/`. Each package uses a v2 `plugin.json` manifest and a Python entry point. Keep package IDs, device kinds, and existing action and output names stable across upgrades. Add `requires_pinpilot` when you depend on a particular host version. [Protocol and package reference](https://github.com/esparham/PinPilot/blob/main/docs/plugin-protocol-v2.md)

Use **Validate**, **Run mock test**, and **Export ZIP** in the extension for a single package. To build all packages, set up the [PinPilot development checkout](https://github.com/esparham/PinPilot/blob/main/docs/DEVELOPMENT.md) alongside this repository and run from this repository's root. The host checkout supplies the Vue panel compiler.

```sh
PINPILOT_HOST=../PinPilot ../PinPilot/.venv/bin/python build.py
```

Local packages appear under `dist/`. The GitHub Actions release workflow builds the archives and publishes the signed catalog consumed by Marketplace.

## Test before pushing

Set up the PinPilot checkout alongside this repository. From the
PinPilot-Plugins root, prepare the Python and browser test dependencies.

```sh
export PINPILOT_HOST=../PinPilot
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r "$PINPILOT_HOST/backend/requirements.txt" \
  -r "$PINPILOT_HOST/backend/plugins/hardware_interfaces/pico_interface/requirements.txt" \
  -r requirements-test.txt
npm --prefix "$PINPILOT_HOST/frontend" ci
npm --prefix "$PINPILOT_HOST/frontend" run build:plugin-ui
npm ci
npx playwright install chromium
```

Run `python -m tests` for all plugins or `python -m tests email_client` for one.
Use the package folder name under `plugins/<category>/`. This is also the command
run by **PinPilot: Run Plugin Tests** for the selected package when you open this
repository in a trusted VS Code workspace. Use the same setup on a Remote SSH
host. Keep the PinPilot checkout next to this repository or make
`PINPILOT_HOST` available to the workspace extension host.

For add-ons, put test files in `plugins/<category>/<package-folder-name>/tests/`.
Bundled plugin suites live in `bundled/<category>/<package-folder-name>/tests/`
and exercise the bundled source in `PINPILOT_HOST`. To run a bundled suite from
VS Code, add both checkouts to the same trusted workspace and select the bundled
plugin folder in PinPilot. Install Mosquitto to exercise the Pico broker integration.
If the broker is confined by AppArmor, set `PINPILOT_MOSQUITTO_TEST_DIR` to a
private directory that the broker profile allows it to read.

Add a `test_*.py` file in the owning plugin's suite with a
`unittest.TestCase` that exercises the plugin with mock inputs. Shared test
fixtures are in `tests/`. Panel tests compile the plugin panel into a temporary
directory and drive it with Chromium. CI runs each plugin suite before creating
ZIPs, validates the archives with PinPilot's runtime validator, and checks
installation in a disposable mock host against the source manifests. The
release ZIPs are built from the package directories under `plugins/`.

## Updates for bundled plugins

Retain the bundled package's plugin ID and device kinds. Set `"bundled_update": true` and an explicit `requires_pinpilot` range in `plugin.json`. Set the update's version higher than the version shipped with the compatible host. Release builds include compiled panels and the catalog metadata required by the host. The shared UI controls remain available through `window.PinPilotUI`.

PinPilot offers the update through Marketplace on installations with a bundled recovery copy. **Repair** restores the copy from the installed PinPilot release and preserves device settings and workflow bindings.
