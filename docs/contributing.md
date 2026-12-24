# Contributing

## Layout

| Path | |
| --- | --- |
| `builder/` | Dashboard (Flask), config schema and loader, wizard, firmware build (`firmware.py`), Dockerfile |
| `builder/boards/` | Board presets |
| `builder/chips.py` | Chip GPIO tables and ESP-IDF minimums |
| `firmware/` | Pinned esp-thread-br version, patch, and ESP-IDF versions (`idf.yaml`) |
| `components/otbr_ota/` | The router's OTA endpoint and live log |
| `docs/` | This site |
| `compose.yaml` | End-user deployment |
| `deploy/compose.build.yaml` | Override to build the image from source |

## Run locally

```sh
python3 -m venv .venv
.venv/bin/pip install pyyaml jsonschema flask waitress zeroconf pytest
.venv/bin/pytest
OTBR_CONFIG=/tmp/cfg OTBR_DATA=/tmp/data .venv/bin/python -m builder.app   # http://localhost:8090
```

Building firmware needs the container (ESP-IDF and its tools). To run a server from a checkout:

```sh
./scripts/deploy_builder.sh --source    # OTBR_BUILDER_HOST=root@host
```

## Add a board

Add `builder/boards/<id>.yaml` with `title`, `description`, `docs_url`, `host`, `rcp` and `uart`
(see the existing presets), and a page under `docs/boards/`.

## Docs

```sh
pip install -r docs/requirements.txt
zensical serve      # http://127.0.0.1:8000
```

The site is built with [Zensical](https://zensical.org) from `mkdocs.yml`.

## Releases

Versions are `YYYY.MM.N`, stored in `VERSION`. Every push to `main`:

1. runs the tests;
2. if tag `v<VERSION>` doesn't exist yet, creates it and a GitHub release;
3. builds and pushes the image `ghcr.io/kdpuvvadi/otbr-builder` (`<VERSION>`, `<YYYY.MM>`,
   `latest`) for amd64 and arm64;
4. publishes these docs as version `<YYYY.MM>` with the alias `latest`.

Pushes that keep `VERSION` release nothing; they update the `dev` docs. Bump `VERSION` in the
commit that should ship.
