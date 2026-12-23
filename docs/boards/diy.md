# DIY boards and chips

Any ESP32-S3 can be the host, and an ESP32-H2, C6, C5 or S31 the RCP. Wire four signals plus
ground and describe them with a [custom board](../components/board.md).

## Wiring

| Host (ESP32-S3) | | RCP |
| --- | --- | --- |
| `host_tx_pin` | → | UART RX (UART0 default unless `rcp_rx_pin` is set) |
| `host_rx_pin` | ← | UART TX (UART0 default unless `rcp_tx_pin` is set) |
| `reset_pin` | → | EN |
| `boot_pin` | → | boot strapping pin (GPIO 9 on the H2 and C6; see the datasheet for others) |
| GND | — | GND |

```yaml
board:
  type: custom
  host:
    chip: esp32s3
    flash_size: 16MB
  rcp:
    chip: esp32c6
    reset_pin: 7
    boot_pin: 8
  uart:
    host_tx_pin: 5
    host_rx_pin: 4
    baud_rate: 460800
```

## Choosing pins

The editor checks pins against the chip tables on the [Boards](index.md#chips) page:

- **Errors:** pins the chip doesn't have, SPI flash pins, a pin used twice, RCP UART pins above 25.
- **Warnings:** strapping pins, USB pins, PSRAM and console pins.

Keep the RCP on its UART0 default pins. The host updates the RCP through the RCP's ROM
bootloader on those pins, so custom RCP UART pins break RCP updates from the host.

## RCP chips

| RCP | Notes |
| --- | --- |
| ESP32-H2 | Upstream default. |
| ESP32-C6 | Supported upstream. |
| ESP32-C5 | Added by the builder's patch; ESP-IDF v5.5 or newer. |
| ESP32-S31 | Added by the builder's patch; ESP-IDF v6.1 or newer; pin table not verified. |
