# esp_idf

`esp_idf` picks the ESP-IDF release the firmware is built with, and lets you override sdkconfig
options for the host and the RCP.

```yaml
esp_idf:
  version: v6.1.1
  sdkconfig:
    CONFIG_LWIP_MAX_SOCKETS: 16
  rcp_sdkconfig:
    CONFIG_OPENTHREAD_LOG_LEVEL_DYNAMIC: false
```

## Configuration variables

**version** (*Optional*, string, default `recommended`)
:   An ESP-IDF release tag such as `v6.1.1`, or `recommended` for the version tested with this
    builder release. The builder installs each version on first use. The dashboard offers every
    release that is at least the firmware minimum and every chip's minimum.

**sdkconfig** (*Optional*, mapping)
:   Host (border router) sdkconfig options, applied after the builder's own. Keys are
    `CONFIG_...` names; values are booleans, integers or strings.

**rcp_sdkconfig** (*Optional*, mapping)
:   The same for the RCP's `ot_rcp` firmware. Changing it rebuilds the RCP firmware.

## Version limits

| | ESP-IDF |
| --- | --- |
| Recommended | v6.1.1 |
| Firmware minimum | v5.5 |
| ESP32-S3 | v5.0 or newer |
| ESP32-H2, ESP32-C6 | v5.1 or newer |
| ESP32-C5 | v5.5 or newer |
| ESP32-S31 | v6.1 or newer |

!!! warning "Managed options"
    The builder sets the partition table, app version, rollback, pins, RCP target and baud rate
    itself. Overriding those in `sdkconfig` triggers a warning, and can break OTA updates.
