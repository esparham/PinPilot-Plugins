# PinPilot official plugins

This repository publishes optional protocol v2 packages for [PinPilot](https://github.com/esparham/PinPilot). Start with **Plugins → Marketplace** in PinPilot, or download a single `.pinpilot.zip` from Releases and upload it under **Installed**. Installation needs access to PyPI for any missing dependencies.

| Package | Device |
| --- | --- |
| gpiozero-dht22 | DHT11 and DHT22 temperature and humidity |
| gpiozero-distance | HC-SR04 ultrasonic distance |
| gpiozero-mcp3008 | Single-channel MCP3008 analog input |
| gpiozero-pir | PIR motion sensor |

The multi-channel MCP3008 hardware interface ships with PinPilot. These packages require the host SDK with `backend.plugins.sdk.gpio_hooks`. For real Pi GPIO, ensure the service user can access GPIO and SPI as needed. Building lgpio from source may require SWIG, Python headers and a compiler.

## First release

1. Merge the corresponding PinPilot changes to the public host repository first. CI checks packages against its default branch.
2. Create an empty public GitHub repository called `esparham/PinPilot-Plugins`. Keep Actions enabled.
3. Before pushing, add the base64 Ed25519 private seed as an Actions repository secret named `CATALOG_SIGNING_KEY`. On the original development machine, the seed is in `.git/catalog.key`. Use the GitHub CLI from this directory to avoid displaying the value.

   ```sh
   gh secret set CATALOG_SIGNING_KEY --repo esparham/PinPilot-Plugins < .git/catalog.key
   ```

   Back up the key securely. It is local to this checkout and excluded from Git. A new clone will not have the key. To rotate, release PinPilot with the new public key in `backend/plugins/marketplace.py` and update the secret before publishing the next catalog.
4. Push main. Check **Actions → Validate and publish plugins** and **Releases → Latest**. Each release contains a signed catalog.json and all four archives. Keep the latest release reserved for the catalog. Use **Run workflow** on main to retry.

Protect main and review changes to build.py, dependencies and workflows before merging. Plugin Python runs with the service account's permissions.

## Development

Clone PinPilot beside this checkout and set up its Python environment. Run from here.

```sh
../PinPilot/.venv/bin/python -m unittest
../PinPilot/.venv/bin/python build.py
PYTHONPATH=../PinPilot ../PinPilot/.venv/bin/python integration.py
```

Keep each plugin under `plugins/<category>/<folder>` with plugin.json at its root, localized name and description in locales/en.json and locales/de.json, and its own requirements.txt. Only include distributable files. Keep plugin IDs and device kinds stable. Increment the changed plugin's numeric major.minor.patch version before merging. Unchanged plugins keep their versions. The workflow publishes a complete snapshot under a unique catalog tag so packages and checksums stay together. The client compares versions per plugin and never automatically downgrades.
