# Boards

An ESP32 Thread border router is two chips: a Wi-Fi **host** that runs the border router
(OpenThread, the web UI and the OTA endpoint), and an 802.15.4 **radio co-processor (RCP)** that
runs Espressif's `ot_rcp` firmware. They talk Spinel over a UART. The host also flashes the RCP,
using its reset and boot pins, so both chips are updated together.

## Preset boards

Use the id as `board:` in the device YAML.

| Board | id | Host | RCP | Host TX / RX | Reset / Boot |
| --- | --- | --- | --- | --- | --- |
| [ESP Thread Border Router v1.2](esp-thread-br-v1.2.md) | `esp-thread-br-v1.2` | ESP32-S3 8 MB | ESP32-H2 | 18 / 17 | 7 / 8 |
| [ESP32-S3-DevKitC + ESP32-H2-DevKitM](esp32s3-devkitc-esp32h2-devkitm.md) | `esp32s3-devkitc+esp32h2-devkitm` | ESP32-S3 8 MB | ESP32-H2 | 5 / 4 | 7 / 8 |

Anything else: see [DIY boards and chips](diy.md).

## Chips

| Chip | Role | GPIOs | SPI flash (unusable) | Strapping (warning) | USB (warning) | UART0 TX / RX | ESP-IDF |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ESP32-S3 | host | 0-21, 26-48 | 26-32 | 0, 3, 45-46 | 19-20 | 43 / 44 | v5.0 |
| ESP32-H2 | RCP | 0-27 | 15-21 | 2-3, 8-9, 25 | 26-27 | 24 / 23 | v5.1 |
| ESP32-C6 | RCP | 0-30 | 24-30 | 4-5, 8-9, 15 | 12-13 | 16 / 17 | v5.1 |
| ESP32-C5 | RCP | 0-28 | 16-22 | 2, 7, 25-28 | 13-14 | 11 / 12 | v5.5 |
| ESP32-S31 | RCP | 0-60 | | | | | v6.1 |

On the ESP32-S3, GPIO 33-37 are used by octal PSRAM on some modules and give a warning, and
GPIO 43/44 are the console UART.

!!! note "ESP32-S31"
    The ESP32-S31 GPIO table isn't verified against the datasheet yet; only the pin range is
    checked.
