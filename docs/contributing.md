# Contributing

## Layout

| Path | |
| --- | --- |
| `otbr_builder/` | The Python package: dashboard (Flask), config schema and loader, wizard, firmware build (`firmware.py`), `esp-otbr-builder` command (`cli.py`) |
| `otbr_builder/boards/` | Board presets |
| `otbr_builder/chips.py` | Chip GPIO tables and ESP-IDF minimums |
| `otbr_builder/sources/` | Pinned esp-thread-br version and patch, ESP-IDF versions (`idf.yaml`), and the router's OTA component (`components/otbr_ota/`) |
| `docs/` | This site |
| `pyproject.toml` | The `esp-otbr-builder` package (version from `VERSION`) |
| `Dockerfile` | The container image: the same package, plus the tools ESP-IDF needs |
| `compose.yaml` | End-user deployment |
| `deploy/compose.build.yaml` | Override to build the image from source |

## Run locally

```sh
python3 -m venv .venv
.venv/bin/pip install -e . pytest
.venv/bin/pytest
.venv/bin/esp-otbr-builder dashboard /tmp/cfg --data /tmp/data   # http://localhost:8090
```

Firmware builds run on Linux, macOS and Windows; the first one downloads ESP-IDF and its tools. To run a
server from a checkout with the container:

```sh
./scripts/deploy_builder.sh --source    # OTBR_BUILDER_HOST=root@host
```

## Add a board

Add `otbr_builder/boards/<id>.yaml` with `title`, `description`, `docs_url`, `host`, `rcp` and `uart`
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
