# Changelog

Releases are listed newest first. Full notes for each are on
[GitHub releases](https://github.com/kdpuvvadi/otbr-builder/releases).

## Next release

- **`ota.key` is optional.** Without it the router is open: it takes installs and log requests from
  anyone on the network, and `validate` warns about it. `/ota/status` reports `locked`.
- **Adopt:** `esp-otbr-builder adopt <config>`, or **Adopt** in the dashboard's discovery list,
  locks an open router with the config's `ota.key`. The router stores the key in NVS.
- **Improv serial:** a router without `wifi.ssid` also takes Wi-Fi details over USB with
  [Improv](https://www.improv-wifi.com/serial/), next to the setup access point. Turn it off with
  `wifi: {improv: false}`.
- **Release images:** every release attaches a ready-made image for each board preset, with no
  Wi-Fi details and no OTA key. Flash it, set up Wi-Fi, then adopt it with the builder.
- **[Install from the browser](install.md):** pick a version and a board and flash the release
  image over USB with ESP Web Tools, then connect it to Wi-Fi over Improv.

## 2026.12.7

- **`esp-otbr-builder` on PyPI:** `pip install esp-otbr-builder` for Linux, macOS and Windows,
  with `wizard`, `validate`, `build`, `flash` (USB or `--ota`), `logs` and `dashboard` commands that
  work on YAML files you write yourself. See [Command line](guides/command-line.md). The container
  image runs the same package; `compose.yaml` does not change.
- Firmware is built with Python instead of a shell script, so builds no longer need Docker.

## 2026.12.4

- **Documentation site** with versioned docs, published to GitHub Pages for every release.
- **`compose.yaml`:** the notes at the top are gone (they live in these docs now), and the
  `./esp` volume is optional and commented out. Each volume has a short comment. If you use the
  ESP-IDF cache across updates, uncomment `./esp:/opt/esp` or add it in `compose.override.yaml`;
  see [Docker Compose](reference/compose.md#volumes).
- The device side panel keeps its scroll position while the dashboard refreshes.
- The dashboard footer stays at the bottom of the window.

## 2026.12.3

- Firmware versions are now `<builder release>-<ESP-IDF>`, for example `2026.12.3-v6.1.1`,
  instead of a build timestamp. Routers on older firmware show *update available* once.
- *Update available* also compares the latest build with the build last installed, so config
  changes still show up.

## 2026.12.2

- The dashboard notifies you of new builder releases.
- `compose.yaml` for end users, running the released image.
- Favicon.

## 2026.12.1

- First release: dashboard, YAML configs with validation, board presets and custom boards,
  network, USB and manual installs, live router logs, build reuse, and multi-arch images on GHCR.
