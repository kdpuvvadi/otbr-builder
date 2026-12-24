#!/bin/bash
# Deploy the builder to a server with the end-user compose.yaml.
#   ./scripts/deploy_builder.sh                 # released image (OTBR_VERSION in the server's .env, default latest)
#   ./scripts/deploy_builder.sh --source        # build the image from this checkout instead
#   OTBR_BUILDER_HOST=root@host ./scripts/deploy_builder.sh
# Device configs, secrets, the server's .env and compose.override.yaml (keeps ./esp mounted) are never overwritten.
set -eo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
HOST="${OTBR_BUILDER_HOST:-root@10.20.30.197}"
DEST=/var/otbr-builder
IP="${HOST#*@}"

ssh "$HOST" "mkdir -p $DEST/config $DEST/esp $DEST/data && chmod 700 $DEST/config && rm -rf $DEST/builder
  [ -f $DEST/.env ] || printf 'PUBLIC_URL=http://$IP:8090\nTZ=%s\n' \"\$(cat /etc/timezone 2>/dev/null || echo UTC)\" > $DEST/.env
  [ -f $DEST/compose.override.yaml ] || printf 'services:\n  otbr-builder:\n    volumes:\n      - ./esp:/opt/esp\n' > $DEST/compose.override.yaml"
rsync -a "$ROOT/compose.yaml" "$HOST:$DEST/compose.yaml"

if [ "$1" = "--source" ]; then
  ssh "$HOST" "mkdir -p $DEST/src && rm -rf $DEST/src/builder $DEST/src/firmware $DEST/src/components"
  rsync -az --delete --exclude __pycache__ --exclude '*.pyc' \
    "$ROOT/VERSION" "$ROOT/.dockerignore" "$ROOT/Dockerfile" "$ROOT/pyproject.toml" "$ROOT/README.md" "$ROOT/LICENSE" \
    "$ROOT/otbr_builder" "$HOST:$DEST/src/"
  rsync -a "$ROOT/deploy/compose.build.yaml" "$HOST:$DEST/compose.build.yaml"
  ssh "$HOST" "cd $DEST && docker compose -f compose.yaml -f compose.override.yaml -f compose.build.yaml up -d --build --remove-orphans && docker compose ps"
else
  ssh "$HOST" "cd $DEST && rm -rf src compose.build.yaml && docker compose pull && docker compose up -d --remove-orphans && docker compose ps"
fi
echo "Dashboard: http://$IP:8090"
