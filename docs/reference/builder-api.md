# Builder HTTP API

The dashboard is a static page on top of a JSON API on port 8090. The API has no authentication:
keep the builder on a trusted network, or behind a reverse proxy that adds it.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/info` | Builder version, ESP-IDF versions, current build |
| `GET` | `/api/update` | Latest builder release; `?force=1` checks GitHub now |
| `GET` | `/api/schema` | Device config JSON Schema, with board and chip lists filled in |
| `GET` | `/api/boards`, `/api/chips` | Board presets and chip tables |
| `GET` | `/api/devices` | All devices with validation and router status |
| `POST` | `/api/devices` | Create a device |
| `GET` | `/api/devices/<name>` | One device |
| `GET`, `PUT` | `/api/devices/<name>/config` | Read or save the YAML |
| `DELETE` | `/api/devices/<name>` | Delete a device |
| `POST` | `/api/devices/<name>/validate` | Validate YAML without saving |
| `GET` | `/api/devices/<name>/status` | Router status, fetched now |
| `GET` | `/api/devices/<name>/device-log?since=N` | Live router log (proxies the router's `/log`) |
| `POST` | `/api/devices/<name>/install` | Build and install; body `{"mode": "ota" \| "usb" \| "download"}` |
| `GET` | `/api/devices/<name>/builds` | Build history |
| `GET` | `/api/devices/<name>/builds/<id>/log` | Build or install log |
| `DELETE` | `/api/devices/<name>/builds/<id>` | Delete a build |
| `GET` | `/api/discover` | Border routers found over mDNS |
| `GET` | `/api/secrets` | Secret names |
| `GET`, `PUT`, `DELETE` | `/api/secrets/<name>` | Read, set (or `{"generate": true}`) and delete a secret |
| `GET` | `/images/<name>/<id>/manifest.json` | ESP Web Tools manifest for a build |
| `GET` | `/images/<name>/<id>/<file>` | Build files: `ota_with_rcp_image`, `sdkconfig`, `build.log`, `build_inputs.json` |

## Install options

`POST /api/devices/<name>/install` also takes:

`rebuild_rcp`
:   Rebuild the RCP firmware even if a cached build matches.

`clean`
:   Delete the build tree first.

`force`
:   Build even if an unchanged config could reuse the last build.

The response says whether a build was `reused` and whether the router is already `up_to_date`.
