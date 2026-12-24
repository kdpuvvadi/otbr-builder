# ESP Thread Border Router v1.2

![ESP Thread Border Router / Zigbee Gateway board](../assets/boards/esp-thread-br-v1.2.jpg){ width="240" align="right" }

Espressif's ESP Thread Border Router / Zigbee Gateway board: an ESP32-S3 host (8 MB flash) and an
ESP32-H2 radio co-processor on the same PCB.
[Espressif hardware docs](https://docs.espressif.com/projects/esp-thread-br/en/latest/hardware_platforms.html)
and [product page](https://www.espressif.com/en/dev-board/esp-thread-border-routerzigbee-gateway-en).
Board photo: Espressif Systems.

```yaml
board: esp-thread-br-v1.2
```

| | |
| --- | --- |
| Host | ESP32-S3, 8 MB flash |
| RCP | ESP32-H2 |
| Host TX → RCP RX | GPIO 18 |
| Host RX ← RCP TX | GPIO 17 |
| RCP reset (EN) | host GPIO 7 |
| RCP boot | host GPIO 8 |
| RCP UART pins | H2 UART0 defaults (TX 24, RX 23) |
| Baud rate | 460800 |

## First install

Connect the board's USB port to your computer and use **Install > Plug into this computer**. Later
installs go over the network.
