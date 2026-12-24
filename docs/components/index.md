# Configuration

Each border router is one YAML file, `config/<name>.yaml`. The top-level keys work like ESPHome
components: each one configures a part of the firmware.

```yaml
otbr:            # required: name and network address
  name: living-room
  address: 192.168.1.50

board: esp-thread-br-v1.2    # required: a preset id, or a custom board

esp_idf:         # optional: ESP-IDF version and sdkconfig overrides
  version: recommended

wifi:            # optional: omit to set up Wi-Fi from the access point or Improv
  ssid: !secret wifi_ssid
  password: !secret wifi_password

ota:             # OTA updates
  key: !secret living_room_ota_key

thread:          # optional
  auto_start: true
```

| Key | Required | Page |
| --- | --- | --- |
| `otbr` | yes | [otbr](otbr.md) |
| `board` | yes | [board](board.md) |
| `esp_idf` | no | [esp_idf](esp_idf.md) |
| `wifi` | no | [wifi](wifi.md) |
| `ota` | no (recommended: without `ota.key` anyone on the network can install firmware) | [ota](ota.md) |
| `thread` | no | [thread](thread.md) |

Values can come from `secrets.yaml` with `!secret <name>`; see [Secrets](secrets.md).

## Validation

Configs are checked in two stages, in the editor as you type and again before every build.

1. **Schema.** The file is checked against the builder's JSON Schema. This catches unknown keys,
   wrong types, values outside the allowed list, and malformed `CONFIG_` keys.
2. **Chip checks.**
    - **Errors** stop the build:
        - GPIOs that don't exist on the chip, or that the SPI flash uses.
        - The same pin used twice.
        - RCP UART pins above 25 (the limit in `ot_rcp`).
        - An ESP-IDF version older than the firmware minimum or a chip's minimum.
        - A version tag that isn't an ESP-IDF release.
    - **Warnings** don't:
        - Strapping, USB, PSRAM or console pins.
        - Custom RCP UART pins (the host can't update the RCP through its ROM bootloader then).
        - `sdkconfig` overrides of options the builder manages.

Every issue points at its line in the YAML.
