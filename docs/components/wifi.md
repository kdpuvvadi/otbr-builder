# wifi

`wifi` sets the network the router joins on boot.

```yaml
wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password
```

## Configuration variables

**ssid** (*Required*, string)
:   Network name.

**password** (*Optional*, string)
:   Network password. Leave it out for open networks.

## Without Wi-Fi

Omit the `wifi` block and the router starts a setup access point, `ESP-ThreadBR-XXXX`. Join it and
open `http://192.168.4.1` to enter Wi-Fi details; the router stores them and reconnects on later
boots.

!!! tip
    Keep credentials in `secrets.yaml` with `!secret` so the device YAML can be shared. See
    [Secrets](secrets.md).
