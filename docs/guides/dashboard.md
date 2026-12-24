# The dashboard

The dashboard lists your border routers and is where you edit, build, install and watch them.

## Device cards

Each device in `config/` gets a card with its status:

| Status | Meaning |
| --- | --- |
| Online | The router's OTA endpoint answers. |
| Offline | The endpoint doesn't answer, or no address is set. |
| Update available | The router runs firmware from an older builder release, or not the latest build of this config. **Update** builds and installs it over the network. |
| Errors / warnings | The YAML fails validation, or has warnings. |

Use the search box and **Filters** (online, offline, needs attention, update available) to narrow
the list, and the toggle next to them to switch between cards and a table.

## Device details

Click a card to open the side panel. It shows the board and chips, the ESP-IDF version, what the
router reports (firmware version, partition, uptime, reset reason, RCP version), the last build,
the build last installed, and recent router events. From here you can **Edit**, **Install** and
open **Logs**.

## Editor

**Edit** opens the YAML editor. It validates as you type and marks problems on their line.
Press ++ctrl+space++ for autocomplete: keys, board ids, chips, flash sizes and baud rates come from
the schema. **Save** writes `config/<name>.yaml`; **Validate** shows every issue with an
explanation. See [Configuration](../components/index.md) for all options.

## Logs

**Logs** shows a live log from the router itself: everything the firmware prints, streamed from
its in-memory log buffer (8 KB by default). It needs the device's OTA key, like installs do.
Lines are coloured by level, as in ESPHome.

Build logs and install logs are separate: open them from **Build history** or from the install
dialog.

## Build history

The device menu (**⋮**) has **Build history**. Only the useful builds are kept: the newest, the
newest successful one, and the one last installed on the router. Each entry shows its status,
chips and ESP-IDF version, opens its log, can be installed again without rebuilding, or deleted.

## Secrets

**Secrets** in the main menu lists the values in `config/secrets.yaml`. Values are hidden; click
the eye icon to show one, or the copy icon to copy it. You can add, change and delete secrets
here, and **Generate OTA key** creates a random key. See [Secrets](../components/secrets.md).

## Discover border routers

**Discover border routers** browses mDNS for border routers on the LAN. Each result shows its IP
address, whether it has the OTA endpoint (and which firmware version it runs), and whether a
device config already uses that address.

Routers flashed without an OTA key, for example from the browser installer, are marked **open**:
anyone on the network can install firmware on them. **Adopt** locks one. It uses the config that
points at that address, or asks for a name and creates a config with a generated key in
`secrets.yaml`. The new config assumes the ESP Thread Border Router board; change `board` before
the first install if yours differs.

## Builder updates

When a newer builder release is published, a banner appears above the device list and the menu
button gets a dot. **What's new** shows the release notes and the update command. See
[Updating the builder](updating.md).
