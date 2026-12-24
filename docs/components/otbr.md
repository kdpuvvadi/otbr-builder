# otbr

The `otbr` block names the device and tells the builder where to reach it.

```yaml
otbr:
  name: living-room
  address: 192.168.1.50
  comment: Shelf above the TV
```

## Configuration variables

**name** (*Required*, string)
:   Device name: lowercase letters, digits and dashes, up to 32 characters, starting with a letter
    or digit. It must match the file name: `living-room` lives in `config/living-room.yaml`.

**address** (*Optional*, string)
:   The router's IP address or hostname, optionally with `:port`, for example `192.168.1.50` or
    `otbr-living.local:8081`. The builder uses it for status, logs and installs over the network. Without
    a port it uses [`ota.port`](ota.md). Leave it empty until the router is on your network.

**comment** (*Optional*, string)
:   Free text for your own notes. The builder ignores it.
