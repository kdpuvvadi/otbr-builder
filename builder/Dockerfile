FROM python:3.12-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
        git wget curl ca-certificates xz-utils bzip2 openssl \
        flex bison gperf ccache libffi-dev libssl-dev libusb-1.0-0 dfu-util tzdata \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/app-venv \
    && /opt/app-venv/bin/pip install --no-cache-dir "flask>=3,<4" "waitress>=3,<4" "zeroconf>=0.130" \
        "pyyaml>=6" "jsonschema>=4.18" "patch-ng>=1.17"

# ESP-IDF trees and their toolchains are installed on first use into the /opt/esp volume.
ENV IDF_TOOLS_PATH=/opt/esp/tools \
    IDF_GITHUB_ASSETS=dl.espressif.com/github_assets \
    IDF_CCACHE_ENABLE=1 \
    CCACHE_DIR=/opt/esp/ccache \
    OTBR_DATA=/data \
    OTBR_CONFIG=/config \
    OTBR_REPO=/app

# Built from the repo root: the image carries the firmware sources it builds from.
WORKDIR /app
COPY VERSION ./
COPY firmware ./firmware
COPY components ./components
COPY builder ./builder
RUN printf '#!/bin/sh\ncd /app && exec /opt/app-venv/bin/python -m builder.wizard "$@"\n' > /usr/local/bin/otbr-wizard \
    && chmod +x /usr/local/bin/otbr-wizard

EXPOSE 8090
CMD ["/opt/app-venv/bin/python", "-m", "builder.app"]
