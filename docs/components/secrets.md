# Secrets

Secrets keep Wi-Fi passwords and OTA keys out of device YAML. They live in
`config/secrets.yaml` (file mode 600) and are referenced with `!secret`, as in ESPHome:

```yaml title="config/secrets.yaml"
wifi_ssid: HomeNetwork
wifi_password: correct-horse-battery-staple
living_room_ota_key: 4fJ9...
```

```yaml title="config/living-room.yaml"
wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password
ota:
  key: !secret living_room_ota_key
```

A missing secret is a validation error on the line that uses it.

## Managing secrets

**Secrets** in the dashboard menu lists every secret. Values are hidden until you click the eye
icon; the copy icon copies a value. You can add, change and delete secrets there, and
**Generate OTA key** creates a random key.

The OTA key is passed to each build in a separate file that is deleted when the build finishes;
only its SHA-256 hash ends up in the firmware. The downloadable build inputs have the Wi-Fi
password redacted.

!!! note "Back up `config/`"
    `secrets.yaml` holds the only copy of each router's OTA key. Without it, the next update of
    that router has to be over USB.
