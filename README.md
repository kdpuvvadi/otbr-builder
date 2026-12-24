# OTBR Builder

ESPHome-style dashboard for building and installing OpenThread Border Router firmware
([esp-thread-br](https://github.com/espressif/esp-thread-br)) on ESP32 boards, configured in YAML.

**Documentation: <https://otbr.puvvadi.net/>**

## Run

`compose.yaml`:

```yaml
services:
  otbr-builder:
    image: ghcr.io/kdpuvvadi/otbr-builder:latest
    container_name: otbr-builder
    network_mode: host
    environment:
      PUBLIC_URL: http://<this-host-ip>:8090
      TZ: UTC
    volumes:
      - ./config:/config
      - ./data:/data
    restart: unless-stopped
```

```sh
docker compose up -d
```

The dashboard is at `http://<this-host-ip>:8090`.

## Configure

Each border router is a YAML file in `config/`, for example `config/living-room.yaml`:

```yaml
otbr:
  name: living-room
  address: 192.168.1.50

board: esp-thread-br-v1.2

wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password

ota:
  key: !secret living_room_ota_key
```

Create one with **+ New device** in the dashboard. See the
[documentation](https://otbr.puvvadi.net/) for every option, boards, installing and updating.
