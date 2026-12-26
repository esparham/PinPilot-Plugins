# PinPilot official plugins

This repository publishes optional protocol v2 packages for [PinPilot](https://github.com/esparham/PinPilot). Start with **Plugins → Marketplace** in PinPilot, or download a single `.pinpilot.zip` from Releases and upload it under **Installed**. Installation needs access to PyPI for any missing dependencies.

| Category | Packages |
| --- | --- |
| Hardware | Servo (position and angle), buzzer, infrared receiver, LCD1602, LED bar graph, LED board, seven-segment display, light sensor, MPU6050, addressable LEDs, RC522, relay, rotary encoder, rotary potentiometer, DHT11/DHT22, HC-SR04, PIR |
| Hardware interfaces | L293D motor driver, MCP3008, PCA9685 PWM, ULN2003 stepper motor driver |
| Data sources | Bluetooth LE, Email Client, FTP, Network Monitor, Serial / USB, SSH, Telegram Bot |

For a single MCP3008 channel, install the interface and connect PinPilot's **Analog input** to a channel. These packages require the host SDK with `backend.plugins.sdk.gpio_hooks`. For real Pi GPIO, ensure the service user can access GPIO and SPI as needed. Building lgpio from source may require SWIG, Python headers and a compiler.

## First release

1. Merge the corresponding PinPilot changes to the public host repository first. CI checks packages against its default branch.
2. Create an empty public GitHub repository called `esparham/PinPilot-Plugins`. Keep Actions enabled.
3. Before pushing, add the base64 Ed25519 private seed as an Actions repository secret named `CATALOG_SIGNING_KEY`. On the original development machine, the seed is in `.git/catalog.key`. Use the GitHub CLI from this directory to avoid displaying the value.

   ```sh
   gh secret set CATALOG_SIGNING_KEY --repo esparham/PinPilot-Plugins < .git/catalog.key
   ```

   Back up the key securely. It is local to this checkout and excluded from Git. A new clone will not have the key. To rotate, release PinPilot with the new public key in `backend/plugins/marketplace.py` and update the secret before publishing the next catalog.
4. Push main. Check **Actions → Validate and publish plugins** and **Releases → Latest**. Each release contains a signed catalog.json and all plugin archives. Keep the latest release reserved for the catalog. Use **Run workflow** on main to retry.

Protect main and review changes to build.py, dependencies and workflows before merging. Plugin Python runs with the service account's permissions.

## Development

Clone PinPilot beside this checkout and set up its Python environment and frontend dependencies (Node.js 22.22+). Set PINPILOT_HOST if the host checkout is elsewhere. The build compiles each Vue panel into its package. Run from here.

```sh
npm --prefix ../PinPilot/frontend ci
../PinPilot/.venv/bin/python -m pip install -r plugins/data_sources/email_client/requirements.txt -r plugins/hardware/mpu6050/requirements.txt
../PinPilot/.venv/bin/python -m unittest
../PinPilot/.venv/bin/python build.py
PYTHONPATH=../PinPilot ../PinPilot/.venv/bin/python integration.py
```

Keep each plugin under `plugins/<category>/<folder>` with plugin.json at its root, localized name and description in locales/en.json and locales/de.json, and its own requirements.txt. Only include distributable files. Keep plugin IDs and device kinds stable. Increment the changed plugin's numeric major.minor.patch version before merging. Unchanged plugins keep their versions. The workflow publishes a complete snapshot under a unique catalog tag so packages and checksums stay together. The client compares versions per plugin and never automatically downgrades.


## Updates for bundled plugins

To publish an independent update for a plugin bundled with PinPilot, put the updated package under the usual category and keep its existing plugin ID and device kinds. Set `"bundled_update": true` and an explicit `requires_pinpilot` range in plugin.json. Give the update a version higher than the version shipped with the compatible host. CI compiles the panel, points its HTML at the plugin archive's compiled assets and includes the opt-in flag and host requirement in the signed catalog.

PinPilot offers the update through Marketplace on installations with a bundled recovery copy. **Repair** restores the copy from the installed PinPilot release and preserves device settings and workflow bindings. Host UI controls remain available through `window.PinPilotUI`.
