# Command line

`esp-otbr-builder` builds and installs firmware from a device YAML file you write yourself, without
the dashboard. It works on Linux, macOS and Windows, and the Docker image runs the same package.

## Install

You need Python 3.10 or newer and `git`.

```sh
pip install esp-otbr-builder
esp-otbr-builder --version
```

The first build downloads ESP-IDF and its toolchains (several GB). They are shared by every config
and kept in your user cache folder; set `OTBR_HOME` to put them elsewhere.

!!! warning "Windows: use a short folder"
    ESP-IDF's build paths come close to the 260 character limit of Windows. If a build fails with
    path errors, set `OTBR_HOME` to a short folder such as `C:\otbr`.

## Files

A config is a YAML file in any folder. The commands read `secrets.yaml` from the same folder and
keep their build output in a hidden folder next to the config:

```text
living-room.yaml                      the device config
secrets.yaml                          Wi-Fi password and OTA keys, shared by the configs in the folder
.esp-otbr-builder/living-room/<id>/   one folder per build: images, logs, flash parts
```

The file name is the device name, so `living-room.yaml` needs `otbr.name: living-room`. The format
is the same as the dashboard's; see [Configuration](../components/index.md).

## Commands

### `wizard`

```sh
esp-otbr-builder wizard living-room.yaml
```

Asks for the board, ESP-IDF version, Wi-Fi and OTA key, and writes `living-room.yaml` and
`secrets.yaml` beside it. It will not overwrite an existing file.

### `validate`

```sh
esp-otbr-builder validate living-room.yaml
```

Checks the config and its secrets. Problems are printed as `living-room.yaml:7:3: error: ...`, and
the exit code is 1 when there are errors, so it fits in a pre-commit hook or CI job.

### `build`

```sh
esp-otbr-builder build living-room.yaml
```

Builds the firmware and streams the log. If the config, the OTA key and the firmware sources are
unchanged since the last successful build, that build is reused.

`--rebuild-rcp`
:   Build the radio co-processor firmware again even if a cached build matches.

`--clean`
:   Start from a clean build folder.

`--force`
:   Build again even when nothing changed.

### `flash`

```sh
esp-otbr-builder flash living-room.yaml                 # over USB
esp-otbr-builder flash living-room.yaml --ota           # over the network
```

Builds first if needed, then installs. It takes the build options above.

Over USB it writes the bootloader, partition table, app and RCP firmware with esptool. Wi-Fi
settings stored on the board are kept. Use it for the first install of a new board.

`--device PORT`
:   The serial port, for example `COM3` or `/dev/ttyUSB0`. By default the only ESP board found on
    USB is used.

`--baud RATE`
:   Flashing speed. Default `460800`.

With `--ota` it uploads to `otbr.address` with the config's OTA key, then follows the router
through reboot and verification, and prints the outcome as the dashboard does: *Done* when the new
image is marked valid, or what went wrong, for example that the router rolled back.

`--key KEY`
:   The OTA key the router runs now, for a router still on firmware built with a different key.
    Install once like this; the new firmware carries the key from `secrets.yaml`.

Firmware that is too old to take an upload needs one install over USB first.

### `logs`

```sh
esp-otbr-builder logs living-room.yaml                  # over the network
esp-otbr-builder logs --device COM3                     # serial console
```

Follows the router's live log with the config's OTA key, and reconnects when the router reboots.
Lines are coloured by log level; `--no-color` (or the `NO_COLOR` variable) turns that off. Press
Ctrl-C to stop. `--baud` sets the serial speed (default `115200`).

### `adopt`

```sh
esp-otbr-builder adopt living-room.yaml
esp-otbr-builder adopt living-room.yaml --key OLD_KEY   # replace a key the router already uses
```

Locks a router that runs without an OTA key, for example one flashed from the browser, with the
config's `ota.key`. From then on installs and logs need that key. The config needs `otbr.address`
and `ota.key` (keep the key in `secrets.yaml`). If the router already uses the same key, nothing
changes. If it uses another key, pass that one with `--key`. Routers built with a key compiled in
change keys by installing a build with the new key instead: `flash --ota --key OLD_KEY`.

### `dashboard`

```sh
esp-otbr-builder dashboard ./config --port 8090
```

Runs the [dashboard](dashboard.md) for the configs in a folder. `--data` and `--idf-root` choose
where builds and ESP-IDF go, and `--host` the address to listen on. The container runs this
command.

## Environment

`OTBR_HOME`
:   Folder for the caches shared by all configs: ESP-IDF, toolchains, RCP builds and esp-thread-br
    sources. Default: your user cache folder.

`NO_COLOR`
:   Turns off coloured output.

The dashboard and the command line can share one cache: point the dashboard's `--data` at the
same folder as `OTBR_HOME`.
