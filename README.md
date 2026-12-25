# PinPilot Plugins

Official add-ons for [PinPilot](https://github.com/esparham/PinPilot), a self-hosted automation app for Raspberry Pi and Linux. Install a plugin to add devices, hardware interfaces, or data sources to your PinPilot project.

## Install a plugin

1. Open PinPilot and go to **Plugins → Marketplace**.
2. Find the plugin you want and select **Install**.

You can also download the plugin's `.pinpilot.zip` file from the [latest release](https://github.com/esparham/PinPilot-Plugins/releases/latest) and upload it in PinPilot under **Plugins → Installed**. The PinPilot host needs access to PyPI if installation requires Python dependencies that are missing.

## Available plugins

| Category | Plugins |
| --- | --- |
| Hardware | Addressable LEDs, buzzer, DHT11/DHT22 temperature and humidity sensor, HC-SR04 distance sensor, infrared receiver, LCD1602, LED bar graph, LED board, light sensor, MPU6050, PIR motion sensor, RC522, relay, rotary encoder, rotary potentiometer, servo (position and angle), seven-segment display |
| Hardware interfaces | L293D motor driver, MCP3008 analog-to-digital converter, PCA9685 PWM controller, ULN2003 stepper motor driver |
| Data sources | Bluetooth LE, Email Client, FTP, Network Monitor, Serial / USB, SSH, Telegram Bot |

For physical hardware, enable the relevant interfaces on your Pi and give the PinPilot service account access to them. See the [PinPilot hardware interface guide](https://github.com/esparham/PinPilot/blob/main/docs/HARDWARE_INTERFACES.md) for setup details.

## Develop a plugin

See the [PinPilot plugin development guide](https://github.com/esparham/PinPilot/blob/main/frontend/app/help/en/plugin-development.md) for package structure and examples. The [plugins directory](plugins/) contains the source for the packages listed above.
