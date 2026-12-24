# Router HTTP API

Firmware built by OTBR Builder runs a small HTTP server on [`ota.port`](../components/ota.md)
(8081 by default), next to the border router's own web UI and REST API on port 80. The builder
uses it for status, live logs and installs over the network.

Endpoints marked **key** need `Authorization: Bearer <ota key>`, unless the router is open (built
without [`ota.key`](../components/ota.md) and no key set since). Open routers take them without one.

| Method | Path | Key | Purpose |
| --- | --- | --- | --- |
| `GET` | `/ota/status` | | Firmware and update status (JSON) |
| `POST` | `/ota/upload` | key | Upload an OTA image (request body) |
| `POST` | `/ota/update` | key | Download an OTA image from a URL |
| `GET` | `/ota/log` | | Recent OTA log lines |
| `GET` | `/log?since=N` | key | Live device log |
| `POST` | `/ota/key` | key | Set the OTA key (request body) |
| `DELETE` | `/ota/key` | key | Remove the OTA key; the router is open again |

## GET /ota/status

```json
{
  "version": "2026.12.4-v6.1.1",
  "project": "esp_ot_br",
  "idf": "v6.1.1",
  "built": "Dec 23 2026 21:30:57",
  "partition": "ota_1",
  "pending_verify": false,
  "state": "idle",
  "error": "",
  "uptime_s": 5321,
  "reset_reason": "software",
  "rcp": "...",
  "locked": true
}
```

`version`
:   Firmware version, `<builder release>-<ESP-IDF>`.

`partition`
:   The app partition running now. It changes after a successful update.

`pending_verify`
:   `true` while a new image runs on probation (see
    [`mark_valid_after`](../components/ota.md)). A reboot in this state rolls back.

`state`
:   `idle`, `downloading`, `receiving`, `rebooting` or `failed`. `error` explains `failed`.

`rcp`
:   Version string of the RCP firmware stored on the host.

`locked`
:   `true` when the endpoints marked **key** need the OTA key, `false` for an open router.

## POST /ota/upload

Streams an OTA image (`ota_with_rcp_image`: host app plus RCP firmware) in the request body,
ESPHome-style. The router writes it to its spare partitions and reboots into the new image.

```sh
curl -H "Authorization: Bearer $KEY" --data-binary @ota_with_rcp_image http://<router>:8081/ota/upload
```

## POST /ota/update

The body is an `http://` or `https://` URL; the router downloads the image from it. Older
builders used this; current ones use `/ota/upload`.

## POST /ota/key

The body is the new key: 32 to 128 characters of `A-Z a-z 0-9 _ -`. An open router takes it
without a key, which is how [`adopt`](../guides/command-line.md#adopt) locks one; after that,
changing it needs the current key. The router keeps only the key's SHA-256, in NVS, so it survives
reboots and installs of open images. `DELETE /ota/key` with the current key removes it.

Firmware built with [`ota.key`](../components/ota.md) has the key compiled in and answers both
with `409`; install a build with the new key instead.

```sh
curl --data "$NEW_KEY" http://<router>:8081/ota/key
```

## GET /log

The firmware keeps its recent log output in a ring buffer (8 KB by default). `since` is a byte
offset into the log stream:

- The response body is the log text after `since`.
- `X-Log-Next` is the offset to ask for next.
- `X-Log-Start` is the oldest offset still buffered. If your `since` is below it, output was
  dropped; if it is above `X-Log-Next`, the router rebooted. Either way the response starts at
  `X-Log-Start`.

Poll with the last `X-Log-Next` to follow the log.
