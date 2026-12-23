# board

`board` describes the hardware: the Wi-Fi **host** chip that runs the border router, the 802.15.4
**radio co-processor (RCP)** that talks Thread, and the UART between them.

Use a preset id when your board is one of the [supported boards](../boards/index.md):

```yaml
board: esp-thread-br-v1.2
```

Or describe your own wiring:

```yaml
board:
  type: custom
  host:
    chip: esp32s3
    flash_size: 8MB
  rcp:
    chip: esp32h2
    reset_pin: 7
    boot_pin: 8
  uart:
    host_tx_pin: 5
    host_rx_pin: 4
    baud_rate: 460800
```

To change only a few values of a preset, start from it with `base`:

```yaml
board:
  type: custom
  base: esp32s3-devkitc+esp32h2-devkitm
  uart:
    baud_rate: 921600
```

## Configuration variables

**type** (*Required* for custom boards, string)
:   `custom`.

**base** (*Optional*, preset id)
:   Start from this preset; anything you set overrides it. Without `base`, `host`, `rcp` and
    `uart` are required.

**host** (*Required* without `base`)
:   - **chip** (*Required*): `esp32s3`.
    - **flash_size** (*Required*): `8MB` or `16MB`.

**rcp** (*Required* without `base`)
:   - **chip** (*Required*): `esp32h2`, `esp32c6`, `esp32c5` or `esp32s31`.
    - **reset_pin** (*Required*, GPIO): host GPIO wired to the RCP's EN (reset) pin.
    - **boot_pin** (*Required*, GPIO): host GPIO wired to the RCP's boot strapping pin (GPIO9 on
      the ESP32-H2). The host uses it to put the RCP into its bootloader for RCP updates.

**uart** (*Required* without `base`)
:   - **host_tx_pin** (*Required*, GPIO): host TX, wired to the RCP's RX.
    - **host_rx_pin** (*Required*, GPIO): host RX, wired to the RCP's TX.
    - **rcp_tx_pin** (*Optional*, GPIO or `null`): TX pin on the RCP chip. `null` or omitted
      uses the chip's UART0 default.
    - **rcp_rx_pin** (*Optional*, GPIO or `null`): RX pin on the RCP chip. Same default.
    - **baud_rate** (*Optional*, int): `115200`, `230400`, `460800` (default) or `921600`. The
      builder sets it on both the host and the RCP.

!!! warning "Custom RCP UART pins"
    The host updates the RCP firmware through the RCP's ROM bootloader, which listens on UART0's
    default pins. With custom `rcp_tx_pin`/`rcp_rx_pin`, RCP updates from the host fail. Keep the
    defaults unless your board wires other pins.

## How this maps to firmware

Upstream esp-thread-br names its pin options from the RCP's side, so:

- `host_rx_pin` sets `CONFIG_PIN_TO_RCP_TX` and `host_tx_pin` sets `CONFIG_PIN_TO_RCP_RX`.
- `reset_pin` and `boot_pin` set `CONFIG_DEFAULT_PIN_TO_RCP_RESET` and
  `CONFIG_DEFAULT_PIN_TO_RCP_BOOT`.
- `rcp.chip` selects the RCP target the host flashes. The builder extends upstream's
  ESP32-H2/C6 choice with the C5 and S31.
- `baud_rate` sets the host's Spinel baud rate and patches `ot_rcp`'s fixed rate.
- `rcp_tx_pin`/`rcp_rx_pin` enable `CONFIG_OPENTHREAD_UART_PIN_MANUAL` in `ot_rcp`.

See [Boards](../boards/index.md) for the GPIOs each chip allows.
