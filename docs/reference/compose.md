# Docker Compose

The builder ships as a container image. This `compose.yaml` is all you need:

```yaml title="compose.yaml"
--8<-- "compose.yaml"
```

## Volumes

| Host path | Container path | Holds |
| --- | --- | --- |
| `./config` | `/config` | Device YAML files and `secrets.yaml`. Back this up. |
| `./data` | `/data` | Builds, per-device build trees, the RCP build cache. |
| `./esp` *(optional)* | `/opt/esp` | ESP-IDF releases, toolchains and the compiler cache, several GB. |

The `./esp` volume is commented out by default. Without it, ESP-IDF is installed inside the
container: it works, but every container update (`docker compose pull && docker compose up -d`)
throws it away and the next build downloads it again. Uncomment the line to keep it, or add it
in a `compose.override.yaml` next to `compose.yaml`, which Compose loads automatically:

```yaml title="compose.override.yaml"
services:
  otbr-builder:
    volumes:
      - ./esp:/opt/esp
```

## Settings

Put these in a `.env` file next to `compose.yaml`.

`PUBLIC_URL`
:   This host's LAN URL, for example `http://192.168.1.10:8090`. Routers on older firmware
    download OTA images from it. Recommended.

`TZ`
:   Time zone for timestamps in the dashboard and logs, for example `Europe/Berlin`. Default `UTC`.

`OTBR_VERSION`
:   Image tag to run: a release such as `2026.12.4`, a month such as `2026.12`, or `latest`
    (default). See [Updating the builder](../guides/updating.md).

`OTBR_UPDATE_CHECK`
:   `0` turns off the check for new builder releases. Default `1`.

## Networking

The container uses host networking so mDNS discovery can see the LAN. The dashboard listens on
port 8090. USB flashing from the browser needs HTTPS; put the builder behind a reverse proxy such
as Caddy or Traefik for that.
