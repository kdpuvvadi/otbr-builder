# ota

`ota` configures the router's OTA endpoint: an HTTP server, separate from the border router web
UI on port 80, that the builder uses for status, live logs and installs over the network.

```yaml
ota:
  key: !secret living_room_ota_key
  mark_valid_after: 60s
  port: 8081
```

## Configuration variables

**key** (*Optional*, string)
:   The OTA key: 32 to 128 characters of `A-Z a-z 0-9 _ -`. Keep it in `secrets.yaml`; the wizard
    and **Secrets > Generate OTA key** create one. Only its SHA-256 hash is compiled into the firmware. Uploads,
    remote updates and `GET /log` need it as `Authorization: Bearer <key>`.

    Without a key the image is **open**: anyone on your network can install firmware on the router
    or read its log, and `validate` warns about it. Open routers report `"locked": false` in
    `/ota/status`. Use a key for any router you keep running.

**mark_valid_after** (*Optional*, duration, default `60s`)
:   How long a newly installed image has to run, with the border router web server up, before the
    router keeps it. A crash or reboot before then rolls back to the previous image. Written as a
    number with `s`, `m` or `h`, for example `90s` or `2m`.

**port** (*Optional*, int, default `8081`)
:   Port of the OTA endpoint.

See [Installing firmware](../guides/installing.md#ota-keys) for rotating keys, and the
[Router HTTP API](../reference/router-api.md) for the endpoints.
