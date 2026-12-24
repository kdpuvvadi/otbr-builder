# wifi

`wifi` sets the network the router joins on boot.

```yaml
wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password
```

## Configuration variables

**ssid** (*Optional*, string)
:   Network name. Leave it out to set up Wi-Fi on the router instead (see below).

**password** (*Optional*, string)
:   Network password. Leave it out for open networks.

**improv** (*Optional*, boolean)
:   Without `ssid`, also accept Wi-Fi details over [Improv serial](https://www.improv-wifi.com/serial/)
    on the USB port. Defaults to `true`.

## Without Wi-Fi

Leave out `ssid` (or the whole `wifi` block) and the router waits for Wi-Fi details in two ways:

- **Setup access point:** join `ESP-ThreadBR-XXXX` and open `http://192.168.4.1`.
- **Improv serial:** with the router still on USB, the browser installer (or any Improv client)
  asks for your network right after flashing.

Either one works; the router stores the details and reconnects on later boots. The serial
console starts once Wi-Fi is set up.

```yaml
wifi:
  improv: false  # setup access point only
```

!!! tip
    Keep credentials in `secrets.yaml` with `!secret` so the device YAML can be shared. See
    [Secrets](secrets.md).
