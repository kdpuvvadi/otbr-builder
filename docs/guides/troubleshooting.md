# Troubleshooting

## The card says Offline

- Check `otbr.address`: it must be the router's IP or hostname, with `:port` if
  [`ota.port`](../components/ota.md) isn't 8081.
- The builder runs with host networking; make sure the host can reach the router
  (`curl http://<router>:8081/ota/status`).
- A router on firmware without the OTA endpoint never shows Online. Install over USB once.

## Installing over the network fails with 401

The router runs firmware built with a different OTA key. Use **Router runs firmware with a
different OTA key?** in the install dialog with the old key, or install over USB. See
[OTA keys](installing.md#ota-keys).

## The router rolled back

The new image didn't stay healthy for `mark_valid_after`. Open **Logs** and the install log to
see what happened before the reboot. Common causes are Wi-Fi credentials that don't work and RCP
wiring or baud rate mismatches.

## The RCP doesn't respond

- Check the UART wiring: host TX goes to RCP RX and host RX to RCP TX, with a common ground.
- `baud_rate` must be one of 115200, 230400, 460800 or 921600, and the same on both sides (the
  builder sets both).
- Custom `rcp_tx_pin`/`rcp_rx_pin` stop the host from updating the RCP through its ROM bootloader,
  which uses UART0. Leave them empty unless you have to.

## The first build is slow

The first build for an ESP-IDF version installs that ESP-IDF and its toolchains. Later builds are
incremental. Keep `/opt/esp` on a volume (see [Docker Compose](../reference/compose.md)) so
container updates don't throw that away.

## USB install: no serial port

Web Serial needs Chrome or Edge on an `https://` page or `localhost`. Put the builder behind an
HTTPS reverse proxy, or use **Manual download** and flash with `esptool.py`.

## Home Assistant

Home Assistant's built-in **OpenThread Border Router** integration talks to the border router's
REST API on port 80. Add it with `http://<router-ip>` as the URL. The router then shows up as a
Thread border router under **Settings > Devices & services > Thread**.
