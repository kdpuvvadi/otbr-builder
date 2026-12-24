# Contributing

## Layout

| Path | |
| --- | --- |
| `otbr_builder/` | The Python package: dashboard (Flask), config schema and loader, wizard, firmware build (`firmware.py`), `esp-otbr-builder` command (`cli.py`) |
| `otbr_builder/boards/` | Board presets |
| `otbr_builder/chips.py` | Chip GPIO tables and ESP-IDF minimums |
| `otbr_builder/sources/` | Pinned esp-thread-br version and patch, ESP-IDF versions (`idf.yaml`), and the router's own components (`components/otbr_ota/`, `components/otbr_improv/`) |
| `otbr_builder/release.py` | Release images for the browser installer |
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

A new release also builds one image per board preset (`python -m otbr_builder.release`), attaches
the `.bin` files to the GitHub release and copies them to Cloudflare R2 for the browser installer:

```
firmware/index.json                                   releases, newest first (no-cache)
firmware/<version>/<board>/otbr-<board>-<version>.bin  merged image, flashed at offset 0
firmware/<version>/<board>/manifest.json               ESP Web Tools manifest
```

### Testing before a release

- **Docker:** every push to `main` that changes the builder publishes
  `ghcr.io/kdpuvvadi/otbr-builder:dev` (and `:dev-<commit>`), never `:latest`. Use `:dev` as the
  image tag in `compose.yaml` to try it. Its version reads like `2026.12.7.dev12+gabc1234`.
- **Firmware images:** run the **Release images** workflow by hand (Actions, Run workflow, pick a
  branch). It replaces the dev images in R2 and the index's `dev` entry. The installer shows them
  on the `dev` docs, or on any version of the page with `?dev` in the URL.

### Firmware hosting setup

Done once, for the `publish` job in `release.yml`:

1. Create an R2 bucket and connect a custom domain to it (public access through that domain).
2. Allow the docs site to read it: `npx wrangler r2 bucket cors set <bucket> --file scripts/r2_cors.json`.
   Add your docs domain there if it isn't `https://otbr.puvvadi.net`.
3. Create an R2 API token with **Object Read & Write** on that bucket only.
4. In the GitHub repository, create the environment `firmware` with:

    | Name | Kind | Value |
    | --- | --- | --- |
    | `R2_ACCESS_KEY_ID` | secret | Access key ID of the token |
    | `R2_SECRET_ACCESS_KEY` | secret | Secret access key of the token |
    | `R2_ACCOUNT_ID` | variable | Cloudflare account ID |
    | `R2_BUCKET` | variable | Bucket name |
    | `FIRMWARE_BASE_URL` | variable | The bucket's custom domain, for example `https://otbr-fw.puvvadi.net` |

5. Set `data-firmware-base-url` in `docs/install.md` to the same URL.
