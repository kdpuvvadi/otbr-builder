# Updating the builder

## Release versions

Releases use calendar versions, `YYYY.MM.N`: the year, the month, and a counter that starts at 1
each month. `2026.12.4` is the fourth release in December 2026. Each release is a
[GitHub release](https://github.com/kdpuvvadi/otbr-builder/releases) and a container image:

| Image tag | Points to |
| --- | --- |
| `ghcr.io/kdpuvvadi/otbr-builder:2026.12.4` | that exact release |
| `ghcr.io/kdpuvvadi/otbr-builder:2026.12` | the newest release of that month |
| `ghcr.io/kdpuvvadi/otbr-builder:latest` | the newest release |

Images are built for `linux/amd64` and `linux/arm64`.

## Update notices

The builder checks GitHub for the latest release when the dashboard opens and every 6 hours. When
a newer one exists, the dashboard shows a banner with the release notes. Dismissing it hides it
until the next release. **Check for updates** in the main menu checks right away.

To turn the check off, set `OTBR_UPDATE_CHECK=0` in `.env`.

## Update

In the folder with `compose.yaml`:

```sh
docker compose pull
docker compose up -d
```

Configs, secrets and builds are kept. Routers don't change until you install new firmware: after
a builder update, every router running firmware from the previous release shows *update
available*, and **Update** rebuilds its firmware with the new release and installs it over the network.

## Pin a version

To stay on one release, set it in `.env`:

```sh
OTBR_VERSION=2026.12.4
```

Remove the line to follow `latest` again.

## From the single-router builder

Builders from before multi-device support kept one router's settings in `data/config.json`. On
first start the builder imports them as `config/otbr.yaml` and moves the old builds under it. Set
`otbr_ota_key` in **Secrets** to the key the router currently runs with.
