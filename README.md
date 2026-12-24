# OTBR builder

ESPHome-style dashboard for building and installing OpenThread Border Router firmware
([esp-thread-br](https://github.com/espressif/esp-thread-br)) on ESP32 boards. Each border router
is a YAML file checked against a schema. Pick a board preset (pins included) or describe your own
host + radio co-processor (RCP) wiring. Then install over the network, over USB from the browser,
or by download.

**Documentation: <https://kdpuvvadi.github.io/otbr-builder/>**

```
firmware/              pinned esp-thread-br ref + patch, ESP-IDF versions (idf.yaml)
components/otbr_ota/   OTA endpoint compiled into the router firmware (:8081)
builder/               dashboard (Flask), config schema/loader, wizard, build.sh, Dockerfile
  boards/*.yaml        board presets
  chips.py             per-chip GPIO tables and ESP-IDF minimums
  schema/              JSON Schema for device configs
compose.yaml           end-user deployment (released image from GHCR)
deploy/                compose.build.yaml override to build the image from source
scripts/               deploy_builder.sh
tests/                 pytest
```

## Run

On a Linux host with Docker on the same LAN as your routers, in an empty folder:

```sh
curl -fsSLO https://raw.githubusercontent.com/kdpuvvadi/otbr-builder/main/compose.yaml
echo "PUBLIC_URL=http://<this-host-ip>:8090" > .env    # optional: TZ=..., OTBR_VERSION=2026.12.1 to pin
docker compose up -d                                   # dashboard: http://<this-host-ip>:8090
```

The ESP-IDF install (`/opt/esp`, several GB) lives inside the container unless you uncomment the
`./esp` volume; without it, the first build after each container update downloads ESP-IDF again.

The dashboard shows a banner when a newer release is out (it checks GitHub every 6 hours; set
`OTBR_UPDATE_CHECK=0` to turn that off). To update: `docker compose pull && docker compose up -d`.

To deploy to a server over SSH from this checkout:

```sh
./scripts/deploy_builder.sh            # compose.yaml to root@10.20.30.197:/var/otbr-builder, pull, up
./scripts/deploy_builder.sh --source   # same, but build the image from this checkout
```

Device configs live in `config/<name>.yaml`, secrets in `config/secrets.yaml` (mode 600). The
deploy script never touches them or the server's `.env`. On first start the builder imports the old
single-router settings (`data/config.json`) as `config/otbr.yaml` and moves old builds under it.
Set `otbr_ota_key` in Secrets to the key your router currently runs with.

## New device

In the dashboard, click **+ New device**, or from a shell:

```sh
docker compose exec otbr-builder otbr-wizard      # same as: python -m builder.wizard
```

The wizard asks for the name, address, board (or DIY chips and pins), ESP-IDF version, Wi-Fi, OTA key
and Thread options. It checks every answer as you go, writes `config/<name>.yaml`, and stores Wi-Fi
and the OTA key in `secrets.yaml`.

## Device YAML

Preset board (pins come from `builder/boards/<id>.yaml`):

```yaml
otbr:
  name: otbr-livingroom          # lowercase, digits, dashes; must match the file name
  address: 10.20.30.170          # IP/hostname[:port] of the router's OTA endpoint (default port 8081)
board: esp-thread-br-v1.2
esp_idf:
  version: v6.1.1                # or "recommended" (default): the version tested with this firmware
  sdkconfig:                     # host overrides, applied last
    CONFIG_LWIP_MAX_SOCKETS: 16
  rcp_sdkconfig: {}              # RCP (ot_rcp) overrides, applied last
wifi:                            # omit to boot into the SoftAP setup portal
  ssid: !secret wifi_ssid
  password: !secret wifi_password
ota:
  key: !secret otbr_livingroom_ota_key   # 32-128 chars; only its SHA-256 is compiled in
  mark_valid_after: 60s          # healthy uptime before a new image is kept (else rollback)
  port: 8081
thread:
  auto_start: true
```

DIY board:

```yaml
board:
  type: custom
  base: esp32s3-devkitc+esp32h2-devkitm   # optional: start from a preset and override
  host: {chip: esp32s3, flash_size: 8MB}
  rcp:
    chip: esp32h2            # esp32h2 | esp32c6 | esp32c5 | esp32s31
    reset_pin: 7             # host GPIO -> RCP EN
    boot_pin: 8              # host GPIO -> RCP boot strap (H2: GPIO9)
  uart:
    host_tx_pin: 5           # host TX -> RCP RX
    host_rx_pin: 4           # host RX <- RCP TX
    rcp_tx_pin: null         # null/omitted: the RCP's UART0 default pins
    rcp_rx_pin: null
    baud_rate: 460800        # 115200 | 230400 | 460800 | 921600
```

Presets:

| id | Host | RCP | Host TX/RX | Reset/Boot |
| --- | --- | --- | --- | --- |
| `esp-thread-br-v1.2` | ESP32-S3 8MB | ESP32-H2 | 18 / 17 | 7 / 8 |
| `esp32s3-devkitc+esp32h2-devkitm` | ESP32-S3 8MB | ESP32-H2 | 5 / 4 | 7 / 8 |

### Validation

Validation runs in two stages.

1. **Schema.** Every config is checked against `builder/schema/otbr.schema.json`. This catches
   unknown keys, wrong types, bad enums and malformed `CONFIG_` keys.
2. **Semantic checks.**
   - **Errors:**
     - GPIOs that don't exist on the chip, or that are used by SPI flash.
     - Pins used twice.
     - RCP UART pins above 25 (the limit in `ot_rcp`'s Kconfig).
     - An ESP-IDF version older than the firmware minimum or a chip's minimum (C5: v5.5, S31: v6.1).
     - A version tag that isn't an ESP-IDF release.
   - **Warnings:**
     - Strapping, USB, PSRAM or console pins.
     - Custom RCP UART pins. The host updates the RCP through its ROM bootloader on UART0, so with
       other pins that update fails.
     - `sdkconfig` overrides of options the builder manages.

Errors carry the YAML line, and the editor highlights them. `GET /api/schema` serves the schema
with board and chip enums filled in. The editor uses it for autocomplete (Ctrl-Space).

### How config maps to firmware

- **Host pins.** Upstream names its pin options from the RCP's side:
  - `host_rx_pin` sets `CONFIG_PIN_TO_RCP_TX`.
  - `host_tx_pin` sets `CONFIG_PIN_TO_RCP_RX`.
  - `reset_pin` and `boot_pin` set `CONFIG_DEFAULT_PIN_TO_RCP_RESET` and `CONFIG_DEFAULT_PIN_TO_RCP_BOOT`.
- **RCP chip.** `rcp.chip` selects `CONFIG_OTBR_RCP_TARGET_*`. The patch extends the upstream
  H2/C6 choice with C5 and S31 for RCP updates.
- **Baud rate.** `baud_rate` sets `CONFIG_OTBR_RCP_UART_BAUD` on the host and patches `ot_rcp`'s
  hardcoded rate.
- **RCP UART pins.** `rcp_tx_pin` and `rcp_rx_pin` set `CONFIG_OPENTHREAD_UART_PIN_MANUAL` and the
  matching pin options in `ot_rcp`.
- **RCP build cache.** RCP builds are cached per ESP-IDF version, chip, UART settings,
  `rcp_sdkconfig` and esp-thread-br ref.

## Install

Choose a mode in **Install**:

- **Over the network.** The builder builds the image and streams it to `POST /ota/upload` on the router,
  authenticated with the device's OTA key. It then polls `/ota/status` until the router is back on
  the new version and has marked it valid. If it rolls back instead, the install log reports that.
  Older router firmware without `/ota/upload` downloads the image from `PUBLIC_URL` instead.
- **USB.** Flashes the full image from the browser with ESP Web Tools. This needs Chrome or Edge,
  served over HTTPS or localhost.
- **Download.** Gives you the OTA image (host + RCP), the sdkconfig and the flash manifest.

If you rotate a device's OTA key, the router still runs firmware built with the old key. Install
once with the old key (Install > "Router runs firmware with a different OTA key?") or over USB.

Changing the partition table (for example the 1.5 MB `rcp_fw`) needs one USB flash, because OTA
can't change it.

## Router OTA endpoint (`components/otbr_ota`, port 8081)

| Endpoint | |
| --- | --- |
| `GET /ota/status` | version, project, idf, built, partition, pending_verify, state, error, uptime_s, reset_reason, rcp |
| `POST /ota/upload` | Bearer key; body is the OTA image (streamed, ESPHome-style) |
| `POST /ota/update` | Bearer key; body is an image URL the router downloads |
| `GET /ota/log` | recent OTA log lines |

## Development

```sh
python3 -m venv .venv && .venv/bin/pip install pyyaml jsonschema flask waitress zeroconf pytest
.venv/bin/pytest
OTBR_CONFIG=/tmp/cfg OTBR_DATA=/tmp/data .venv/bin/python -m builder.app   # http://localhost:8090
```

## Releases

Versions are calendar-based, `yyyy.mm.N` (N counts releases within the month), stored in `VERSION`.
Every push to `main` runs the tests and, if tag `v<VERSION>` does not exist yet, creates that tag and
a GitHub release, then builds `ghcr.io/kdpuvvadi/otbr-builder` for amd64 and arm64 tagged
`<VERSION>`, `<yyyy.mm>` and `latest`. Pushes that keep the same `VERSION` release nothing, so bump
it in the commit that should ship. Publishing a release by hand also builds the image.
