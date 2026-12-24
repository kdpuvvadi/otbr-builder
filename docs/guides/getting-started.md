# Getting started

This guide runs the builder with Docker Compose or pip, creates your first device and installs
firmware on it.

!!! tip
    Only want a working border router on a supported board? [Install from the browser](../install.md)
    flashes a ready-made image over USB, with no builder to set up. You can adopt it into the
    builder later.

## What you need

- A computer on the same LAN as your border routers that runs either Docker with the Compose
  plugin, or Python 3.10 or newer with `git` (Linux, macOS or Windows). A small VM or LXC
  container is enough. ESP-IDF and its toolchains take several GB of disk.
- A supported board, or an ESP32-S3 wired to an ESP32-H2, C6 or C5. See [Boards](../boards/index.md).
- For the first install: a USB cable and Chrome or Edge. Later installs go over the network.

## Run the builder

=== "Docker"

    In an empty folder on the host:

    ```sh
    curl -fsSLO https://raw.githubusercontent.com/kdpuvvadi/otbr-builder/main/compose.yaml
    echo "PUBLIC_URL=http://<this-host-ip>:8090" > .env
    docker compose up -d
    ```

    Open `http://<this-host-ip>:8090`. Configs and secrets are kept in `./config`, builds in `./data`.

    !!! tip "Keep ESP-IDF between updates"
        The first build downloads ESP-IDF and its toolchains (several GB) into the container.
        Uncomment the `./esp:/opt/esp` volume in `compose.yaml` so that download survives container
        updates. See [Docker Compose](../reference/compose.md).

=== "pip"

    ```sh
    pip install esp-otbr-builder
    esp-otbr-builder dashboard ./config
    ```

    Open `http://localhost:8090`. Configs and secrets are kept in `./config`. ESP-IDF, toolchains
    and build caches go to your user cache folder (set `OTBR_HOME` to move them).

    You can also skip the dashboard and work from the terminal with a YAML file of your own. See
    [Command line](command-line.md).

## Create a device

Click **New device**. The wizard asks for:

1. **Name**: lowercase letters, digits and dashes. It is also the file name, `config/<name>.yaml`.
2. **Address**: the router's IP or hostname. Leave it empty until the router is on your network.
3. **Board**: a preset, or **Custom** to enter chips and pins.
4. **ESP-IDF version**: keep **recommended** unless you need a specific release.
5. **Wi-Fi**: stored in `secrets.yaml`. Skip it to have the router start a setup access point.
6. **OTA key**: generated for you and stored in `secrets.yaml`.

Every answer is checked as you go. You can also run the wizard from a shell:

=== "Docker"

    ```sh
    docker compose exec otbr-builder otbr-wizard
    ```

=== "pip"

    ```sh
    esp-otbr-builder wizard config/living-room.yaml
    ```

## First install over USB

A new board has no firmware with an OTA endpoint yet, so the first install is over USB:

1. Plug the board into the computer running the browser.
2. On the device card, click **Install** and choose **Plug into this computer**.
3. The builder compiles the firmware. The first build takes a while because ESP-IDF is installed;
   later builds are incremental.
4. Pick the serial port and confirm.

From the command line, plug the board in and run `esp-otbr-builder flash config/living-room.yaml`.

!!! note "USB flashing needs HTTPS"
    Browsers allow Web Serial only on `https://` pages or `localhost`. Put the builder behind an
    HTTPS reverse proxy, or choose **Manual download** and flash with
    [ESP Web Tools](https://web.esphome.io/) or `esptool.py`.

## Connect the router

With Wi-Fi in the config, the router joins your network on boot. Without it, it starts an access
point named `ESP-ThreadBR-XXXX`; join it and open `http://192.168.4.1` to enter Wi-Fi details.

Once the router has an IP address, set `otbr.address` in the device YAML (or in the wizard). The
card turns green when the builder reaches the router's OTA endpoint on port 8081.

## Next steps

- [Install updates over the network](installing.md#over-the-network).
- [Use the command line](command-line.md) to build and install without the dashboard.
- [Tour the dashboard](dashboard.md): logs, build history, secrets.
- [Add the router to Home Assistant](troubleshooting.md#home-assistant) with the built-in
  OpenThread Border Router integration.
