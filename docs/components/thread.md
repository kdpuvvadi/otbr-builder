# thread

`thread` controls how the border router starts its Thread network.

```yaml
thread:
  auto_start: true
```

## Configuration variables

**auto_start** (*Optional*, boolean, default `true`)
:   Join Wi-Fi and form or resume the Thread network on boot. Set it to `false` to start the
    network yourself, for example from Home Assistant or the border router's web UI.

The Thread network itself (name, channel, PAN ID, credentials) is stored on the router. Manage it
from the border router web UI on port 80 or with Home Assistant's OpenThread Border Router
integration.
