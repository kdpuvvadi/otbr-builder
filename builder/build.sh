#!/bin/bash
# Build one device: RCP (ot_rcp for the configured radio chip) and the border router host firmware.
#   build.sh <inputs.json> <out_dir> <rebuild_rcp: 0|1> <clean: 0|1>
# inputs.json comes from builder/config.py build_inputs(); <out_dir>/ota_token holds the OTA key.
set -euo pipefail
INPUTS="$1"
OUT="$2"
REBUILD_RCP="${3:-0}"
CLEAN="${4:-0}"

field() { python3 -c 'import json,sys; v=json.load(open(sys.argv[1]))[sys.argv[2]]; print("\n".join(v) if isinstance(v,list) else v)' "$INPUTS" "$1"; }

REPO="${OTBR_REPO:-/repo}"
IDF_ROOT="${OTBR_IDF_ROOT:-/opt/esp/idf}"
IDF_VER="$(field idf_version)"
HOST_CHIP="$(field host_chip)"
RCP_CHIP="$(field rcp_chip)"
RCP_BAUD="$(field rcp_baud)"
RCP_KEY="$(field rcp_cache_key)"
DEVICE="$(field device)"
export IDF_PATH="$IDF_ROOT/esp-idf-$IDF_VER"
WORK="$OTBR_DATA/work/$DEVICE-$IDF_VER"
RCP_DIR="$OTBR_DATA/rcp/$RCP_CHIP-$RCP_KEY/ot_rcp"
BR="$WORK/esp-thread-br/examples/basic_thread_border_router"

log() { echo "== $*"; }

install_idf() {
  if [[ ! -f "$IDF_PATH/.otbr-installed" ]]; then
    rm -rf "$IDF_PATH"
    mkdir -p "$IDF_ROOT"
    log "Downloading ESP-IDF $IDF_VER"
    curl -fL --retry 3 -o /tmp/esp-idf.zip \
      "https://$IDF_GITHUB_ASSETS/espressif/esp-idf/releases/download/$IDF_VER/esp-idf-$IDF_VER.zip"
    unzip -q /tmp/esp-idf.zip -d "$IDF_ROOT"
    rm /tmp/esp-idf.zip
    # Without .git, IDF reads its version from version.txt.
    [[ -f "$IDF_PATH/version.txt" ]] || echo "$IDF_VER" > "$IDF_PATH/version.txt"
    touch "$IDF_PATH/.otbr-installed" "$IDF_PATH/.otbr-targets"
  fi
  touch "$IDF_PATH/.otbr-targets"
  local missing=()
  for chip in "$HOST_CHIP" "$RCP_CHIP"; do
    grep -qx "$chip" "$IDF_PATH/.otbr-targets" || missing+=("$chip")
  done
  if (( ${#missing[@]} )); then
    log "Installing ESP-IDF $IDF_VER tools for ${missing[*]} (first use only)"
    "$IDF_PATH/install.sh" "$(IFS=,; echo "${missing[*]}")"
    printf '%s\n' "${missing[@]}" >> "$IDF_PATH/.otbr-targets"
  fi
}

install_idf
# cmake and ninja are install-on-request on Linux; this is a no-op once present.
python3 "$IDF_PATH/tools/idf_tools.py" install cmake ninja
set +u
# shellcheck disable=SC1091
. "$IDF_PATH/export.sh" > /dev/null
set -u
idf.py --version

if [[ "$REBUILD_RCP" == 1 || ! -f "$RCP_DIR/build/esp_ot_rcp.bin" ]]; then
  log "Building RCP for $RCP_CHIP ($RCP_BAUD baud, cache $RCP_KEY)"
  rm -rf "$RCP_DIR"
  mkdir -p "$(dirname "$RCP_DIR")"
  cp -r "$IDF_PATH/examples/openthread/ot_rcp" "$RCP_DIR"
  # dependencies.lock holds paths relative to the IDF tree, which break in the copy.
  rm -rf "$RCP_DIR/build" "$RCP_DIR/sdkconfig" "$RCP_DIR/dependencies.lock" "$RCP_DIR/managed_components"
  # ot_rcp hardcodes the Spinel baud rate; the host side reads CONFIG_OTBR_RCP_UART_BAUD.
  sed -i -E "s/(\.baud_rate *= *)460800/\1$RCP_BAUD/" "$RCP_DIR/main/esp_ot_config.h"
  grep -q "baud_rate *= *$RCP_BAUD" "$RCP_DIR/main/esp_ot_config.h" || { echo "could not set RCP baud rate"; exit 1; }
  { printf '\n# Builder settings\n'; field rcp_sdkconfig; } >> "$RCP_DIR/sdkconfig.defaults"
  idf.py -C "$RCP_DIR" set-target "$RCP_CHIP"
  idf.py -C "$RCP_DIR" build
else
  log "Reusing cached RCP build $RCP_CHIP-$RCP_KEY (tick 'Rebuild RCP' to force)"
fi

ETBR_REF="$(tr -d '[:space:]' < "$REPO/firmware/esp-thread-br.ref")"
ETBR_SRC="$OTBR_DATA/src/esp-thread-br-$ETBR_REF"
if [[ ! -d "$ETBR_SRC" ]]; then
  log "Downloading esp-thread-br $ETBR_REF"
  mkdir -p "$OTBR_DATA/src"
  rm -rf "$ETBR_SRC.tmp" && mkdir "$ETBR_SRC.tmp"
  curl -fL --retry 3 "https://codeload.github.com/espressif/esp-thread-br/tar.gz/$ETBR_REF" |
    tar xz -C "$ETBR_SRC.tmp" --strip-components=1
  mv "$ETBR_SRC.tmp" "$ETBR_SRC"
fi

# Patched once per (ref, patch) so synced files keep their mtimes and ninja only rebuilds what changed.
PATCH_SUM="$(sha256sum "$REPO/firmware/esp-thread-br.patch" | cut -c1-12)"
ETBR_PATCHED="$ETBR_SRC-p$PATCH_SUM"
if [[ ! -d "$ETBR_PATCHED" ]]; then
  log "Applying firmware/esp-thread-br.patch"
  rm -rf "$ETBR_PATCHED.tmp"
  cp -a "$ETBR_SRC" "$ETBR_PATCHED.tmp"
  patch -d "$ETBR_PATCHED.tmp" -p1 --forward < "$REPO/firmware/esp-thread-br.patch"
  mv "$ETBR_PATCHED.tmp" "$ETBR_PATCHED"
  find "$OTBR_DATA/src" -maxdepth 1 -name "esp-thread-br-*-p*" ! -name "$(basename "$ETBR_PATCHED")" -exec rm -rf {} +
fi

# Replace a file only when its content changes, so its mtime does not trigger a rebuild.
put() { local tmp; tmp="$(mktemp)"; cat > "$tmp"; if cmp -s "$tmp" "$1"; then rm -f "$tmp"; return 1; fi; install -m "${2:-644}" "$tmp" "$1"; rm -f "$tmp"; }

log "Syncing sources into $WORK"
mkdir -p "$WORK/components" "$WORK/secrets"
chmod 700 "$WORK/secrets"
# Excluded build outputs survive --delete, so builds stay incremental.
rsync -a --delete --exclude 'examples/*/build' --exclude 'examples/*/managed_components' \
  --exclude 'examples/*/sdkconfig' --exclude 'examples/*/sdkconfig.old' --exclude 'examples/*/dependencies.lock' \
  --exclude 'examples/*/sdkconfig.builder' --exclude 'examples/*/version.txt' \
  "$ETBR_PATCHED/" "$WORK/esp-thread-br/"
rsync -a --delete "$REPO/components/otbr_ota/" "$WORK/components/otbr_ota/"
# Kept between builds (the same key is in secrets.yaml): recreating it would force a CMake reconfigure.
put "$WORK/secrets/ota_token" 600 < "$OUT/ota_token" || true
if [[ "$CLEAN" == 1 ]]; then
  log "Clean build: removing build cache and managed components"
  rm -rf "$BR/build" "$BR/managed_components" "$BR/dependencies.lock"
fi

# The version lives in version.txt, not sdkconfig: a new sdkconfig.h would recompile every file.
field project_ver | put "$BR/version.txt" || true
if { printf 'CONFIG_RCP_SRC_DIR="%s"\n' "$RCP_DIR/build"; field host_sdkconfig; } | put "$BR/sdkconfig.builder" 600 ||
   [[ ! -f "$BR/sdkconfig" || "$BR/sdkconfig.defaults" -nt "$BR/sdkconfig" ]]; then
  # Defaults only apply to options missing from sdkconfig, so regenerate it when they change.
  rm -f "$BR/sdkconfig"
fi
IDF_ARGS=(-C "$BR" -D "SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.builder")

# IDF's openthread component compiles the CMake configure time into every file (OPENTHREAD_BUILD_DATETIME), and
# version.txt changes force a configure on each build. Pinning SOURCE_DATE_EPOCH to the last config change for
# the configure step keeps that define stable; compiles still see real time, so the app's build date is right.
EPOCH="$(stat -c %Y "$BR/sdkconfig.builder")"
log "Building border router for $HOST_CHIP"
if [[ ! -f "$BR/build/CMakeCache.txt" ]] || ! grep -q "^IDF_TARGET:STRING=$HOST_CHIP$" "$BR/build/CMakeCache.txt"; then
  SOURCE_DATE_EPOCH="$EPOCH" idf.py "${IDF_ARGS[@]}" set-target "$HOST_CHIP"
fi
SOURCE_DATE_EPOCH="$EPOCH" idf.py "${IDF_ARGS[@]}" reconfigure
idf.py "${IDF_ARGS[@]}" build

cp "$BR/build/ota_with_rcp_image" "$OUT/"
# The published sdkconfig must not carry the Wi-Fi password.
sed 's/^CONFIG_EXAMPLE_WIFI_PASSWORD=.*/CONFIG_EXAMPLE_WIFI_PASSWORD="<redacted>"/' "$BR/sdkconfig" > "$OUT/sdkconfig"
# Full-flash parts for USB flashing (ESP Web Tools). NVS at 0x9000 is not among them.
python3 - "$BR/build" "$OUT" <<'EOF'
import json, shutil, sys
from pathlib import Path
build, out = Path(sys.argv[1]), Path(sys.argv[2])
args = json.loads((build / "flasher_args.json").read_text())
parts = []
for offset, rel in sorted(args["flash_files"].items(), key=lambda kv: int(kv[0], 16)):
    name = Path(rel).name
    shutil.copy(build / rel, out / name)
    parts.append({"path": name, "offset": int(offset, 16)})
(out / "flash_parts.json").write_text(json.dumps(parts, indent=2))
print("== Flash parts: " + ", ".join(f"{p['path']}@{p['offset']:#x}" for p in parts))
EOF
log "BUILD_OK $(wc -c < "$OUT/ota_with_rcp_image") byte OTA image"
