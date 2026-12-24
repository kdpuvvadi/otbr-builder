FROM python:3.12-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
        git wget curl ca-certificates xz-utils bzip2 openssl \
        flex bison gperf ccache libffi-dev libssl-dev libusb-1.0-0 dfu-util tzdata \
    && rm -rf /var/lib/apt/lists/*

# The same package you get from `pip install esp-otbr-builder`, built from this checkout.
WORKDIR /src
COPY pyproject.toml README.md LICENSE VERSION ./
COPY otbr_builder ./otbr_builder
RUN python -m venv /opt/app-venv \
    && /opt/app-venv/bin/pip install --no-cache-dir . \
    && cd / && rm -rf /src

# ESP-IDF trees and their toolchains are installed on first use into the /opt/esp volume.
ENV PATH=/opt/app-venv/bin:$PATH \
    IDF_TOOLS_PATH=/opt/esp/tools \
    IDF_GITHUB_ASSETS=dl.espressif.com/github_assets \
    IDF_CCACHE_ENABLE=1 \
    CCACHE_DIR=/opt/esp/ccache \
    OTBR_DATA=/data \
    OTBR_CONFIG=/config \
    OTBR_IDF_ROOT=/opt/esp/idf

RUN printf '#!/bin/sh\nexec python -m otbr_builder.wizard "$@"\n' > /usr/local/bin/otbr-wizard \
    && chmod +x /usr/local/bin/otbr-wizard

WORKDIR /
EXPOSE 8090
CMD ["esp-otbr-builder", "dashboard", "/config", "--data", "/data", "--idf-root", "/opt/esp/idf"]
