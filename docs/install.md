# Install from the browser

Flash a ready-made border router image over USB without installing the builder. The images come
with every [release](https://github.com/kdpuvvadi/otbr-builder/releases) and have no Wi-Fi details
or OTA key: you set up Wi-Fi after flashing, then adopt the router to lock updates.

<div id="otbr-installer" data-firmware-base-url="https://otbr-fw.puvvadi.net" markdown>

<p class="otbr-installer-row">
  <label>Version <select id="otbr-version" disabled><option>Loading…</option></select></label>
  <label>Board <select id="otbr-board" disabled></select></label>
</p>

<esp-web-install-button id="otbr-install">
  <button slot="activate" class="md-button md-button--primary">Connect and install</button>
  <span slot="unsupported">Your browser can't flash over USB. Use Chrome or Edge on a desktop computer.</span>
  <span slot="not-allowed">Flashing needs a secure (https) page.</span>
</esp-web-install-button>

<p id="otbr-installer-status" class="otbr-installer-status"></p>

</div>

## Steps

1. Connect the board to this computer with a USB data cable. On the ESP Thread Border Router v1.2,
   use the USB port of the ESP32-S3.
2. Pick the version and your board, then **Connect and install** and choose the board's serial port.
3. Allow the erase when asked. Flashing takes a minute or two.
4. When it's done, choose **Connect to Wi-Fi**, pick your network and enter its password. This
   uses [Improv serial](https://www.improv-wifi.com/serial/). The installer then shows a link to the
   router's web page.

If the Wi-Fi step doesn't appear, or you unplugged the board, set up Wi-Fi from the setup access
point instead: join `ESP-ThreadBR-XXXX` from a phone or laptop and open `http://192.168.4.1`.

On first boot the router also updates its radio co-processor (the ESP32-H2), which takes about a
minute.

## Lock updates

!!! warning
    A router installed this way is **open**: anyone on your network can install firmware on it
    until it has an OTA key.

Lock it with the builder, using a config with the router's address and an `ota.key`:

```sh
esp-otbr-builder adopt living-room.yaml
```

Or use **Adopt** next to the router in the dashboard's discovery list. See
[Command line](guides/command-line.md#adopt) and [The dashboard](guides/dashboard.md). After that,
updates from the builder work as for any router you built yourself.

## Files

Each release also has the images as `otbr-<board>-<version>.bin`. They're merged images: write
them at offset `0x0` with `esptool write-flash 0x0 <file>` or any ESP flasher.
