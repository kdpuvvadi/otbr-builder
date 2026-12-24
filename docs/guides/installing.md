# Installing firmware

Click **Install** on a device and choose how to get the firmware onto the router.

## Over the network

The builder compiles the firmware, then streams it to the router's `POST /ota/upload`,
authenticated with the device's OTA key. It follows the router through download, reboot and
verification:

1. The router writes the image to its spare app partition and reboots into it.
2. The new image runs in *pending verify* state. Once it has been healthy for
   [`mark_valid_after`](../components/ota.md) (60 s by default), the router keeps it.
3. If it crashes or reboots before then, the bootloader rolls back to the previous image, and the
   install log says so.

Router firmware older than `/ota/upload` downloads the image from the builder instead, at
`PUBLIC_URL`. Set `PUBLIC_URL` in `.env` to an address the router can reach.

## Plug into this computer

Flashes the full image (bootloader, partition table, app and RCP firmware) from the browser with
ESP Web Tools. Use it for the first install, and whenever the partition table changes. It needs
Chrome or Edge, on an `https://` page or `localhost`.

## Manual download

Builds the firmware and offers the files: the OTA image (host app with the RCP firmware), the
`sdkconfig`, the build inputs (with secrets removed), and the flash manifest for ESP Web Tools or
`esptool.py`. **Download latest image** in the device menu gets the OTA image of the last build.

## Build options

Rebuild radio (RCP) firmware
:   Rebuilds the `ot_rcp` firmware for the radio co-processor even if a cached build matches. RCP
    builds are cached per ESP-IDF version, chip, UART settings, `rcp_sdkconfig` and esp-thread-br
    version.

Clean build files first
:   Deletes the device's build tree and compiles from scratch.

Builds are incremental. If nothing in the config, the OTA key or the firmware sources changed
since the last successful build, the builder reuses that build instead of compiling. If the router
already runs it, the install stops with *already up to date*.

## Firmware versions

Firmware is versioned `<builder release>-<ESP-IDF version>`, for example `2026.12.4-v6.1.1`.
The router reports it at `GET /ota/status`. A device shows *update available* when:

- the router runs firmware from a different builder release than the one you're running (after
  you [update the builder](updating.md)), or
- the latest build differs from the build last installed on the router (after a config change).

Click **Update** on the card or in the side panel to build and install over the network in one step.
Builds are only reused within the same builder release, so after a builder update **Update**
always compiles fresh firmware.

## OTA keys

Each device has an OTA key, normally `!secret <name>_ota_key`. Only its SHA-256 hash is compiled
into the firmware; the router checks the `Authorization: Bearer <key>` header against it.

To rotate a key:

1. Generate a new key in **Secrets** and point `ota.key` at it.
2. Install. The router still runs firmware built with the old key, so open **Router runs firmware
   with a different OTA key?** in the install dialog and enter the old key.
3. From then on the router accepts the new key.

If you've lost the old key, install over USB once.

## Partition table changes

OTA updates replace the app and RCP firmware, never the partition table. When a release changes
the partition layout (for example the size of `rcp_fw`), install over USB once.
