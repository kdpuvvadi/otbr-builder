#!/bin/bash
# Sync the builder and firmware sources to the build server and (re)start it.
#   ./scripts/deploy_builder.sh                 # root@10.20.30.197
#   OTBR_BUILDER_HOST=root@host ./scripts/deploy_builder.sh
# Device configs and secrets live in $DEST/config on the server and are never overwritten.
set -eo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
HOST="${OTBR_BUILDER_HOST:-root@10.20.30.197}"
DEST=/var/otbr-builder

ssh "$HOST" "mkdir -p $DEST/src/components $DEST/config $DEST/esp $DEST/data && chmod 700 $DEST/config"
rsync -az --delete --exclude __pycache__ "$ROOT/builder/" "$HOST:$DEST/builder/"
rsync -az --delete "$ROOT/firmware/" "$HOST:$DEST/src/firmware/"
rsync -az --delete "$ROOT/components/otbr_ota/" "$HOST:$DEST/src/components/otbr_ota/"
rsync -a "$ROOT/deploy/compose.yaml" "$HOST:$DEST/compose.yaml"
ssh "$HOST" "cd $DEST && docker compose up -d --build --remove-orphans && docker compose ps"
echo "Dashboard: http://${HOST#*@}:8090"
