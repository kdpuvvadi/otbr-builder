# ESP32-S3-DevKitC + ESP32-H2-DevKitM

Two Espressif dev kits wired together, matching upstream's
[standalone RCP layout](https://github.com/espressif/esp-thread-br/blob/main/examples/basic_thread_border_router/README_standalone_RCP.md).

```yaml
board: esp32s3-devkitc+esp32h2-devkitm
```

## Wiring

| ESP32-S3 | | ESP32-H2 |
| --- | --- | --- |
| GPIO 4 (host RX) | ← | GPIO 24 (TX) |
| GPIO 5 (host TX) | → | GPIO 23 (RX) |
| GPIO 7 | → | EN |
| GPIO 8 | → | GPIO 9 (boot) |
| GND | — | GND |

Baud rate 460800.

To use other pins, start from this preset and override them:

```yaml
board:
  type: custom
  base: esp32s3-devkitc+esp32h2-devkitm
  uart:
    host_tx_pin: 10
    host_rx_pin: 11
```
