# OTBR Builder

OTBR Builder is a dashboard for building and installing
[OpenThread Border Router](https://openthread.io/guides/border-router) firmware on ESP32 boards.
It builds Espressif's [esp-thread-br](https://github.com/espressif/esp-thread-br) for you, the way
ESPHome builds firmware for sensors.

Each border router is a short YAML file. Pick a supported board and the pins are filled in for
you, or describe your own wiring between the Wi-Fi host chip and the Thread radio
co-processor (RCP). The builder checks the config, compiles the firmware with ESP-IDF, and
installs it over Wi-Fi, over USB from the browser, or as a download.

```yaml title="config/living-room.yaml"
otbr:
  name: living-room
  address: 192.168.1.50

board: esp-thread-br-v1.2

wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password

ota:
  key: !secret living_room_ota_key
```

<div class="grid-cards" markdown>

[**Getting started** Run the builder with Docker Compose and flash your first router.](guides/getting-started.md)

[**Configuration** Every option in a device YAML file.](components/index.md)

[**Boards** Supported boards, chips and DIY wiring.](boards/index.md)

[**Installing firmware** Wireless, USB and manual installs, and OTA keys.](guides/installing.md)

</div>

## What you get

- **A dashboard modelled on ESPHome's.** Device cards with live status, a YAML editor with
  validation and autocomplete, build history, and live logs straight from the router.
- **Checked configs.** A JSON Schema plus chip-aware checks catch wrong pins, pins used twice,
  flash pins, and ESP-IDF versions too old for your chips, before anything compiles.
- **Fast rebuilds.** Builds are incremental and use ccache. An unchanged config reuses its last
  build, and a router that already runs it is left alone.
- **Safe wireless updates.** The router keeps a new image only after it has run healthy for a
  while; otherwise the bootloader rolls back. Updates are authenticated with a per-device key.
- **Releases with update notices.** The dashboard tells you when a newer builder release is out.

## Versions

These docs are versioned with the builder. Use the version selector in the header to read the
docs for the release you run. `latest` is the newest release; `dev` follows the `main` branch.
