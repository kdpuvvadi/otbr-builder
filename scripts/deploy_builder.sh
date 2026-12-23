#!/bin/bash
# Sync the builder and firmware sources to the build server and (re)start it.
#   ./scripts/deploy_builder.sh                 # root@10.20.30.197
#   OTBR_BUILDER_HOST=root@host ./scripts/deploy_builder.sh
# Device configs and secrets live in $DEST/config on the server and are never overwritten.
set -eo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
HOST="${OTBR_BUILDER_HOST:-root@10.20.30.197}"
DEST=/var/otbr-builder

ssh "$HOST" "mkdir -p $DEST/src $DEST/config $DEST/esp $DEST/data && chmod 700 $DEST/config && rm -rf $DEST/builder"
rsync -az --delete --exclude __pycache__ --exclude '*.pyc' \
  "$ROOT/VERSION" "$ROOT/.dockerignore" "$ROOT/builder" "$ROOT/firmware" "$ROOT/components" "$HOST:$DEST/src/"
rsync -a "$ROOT/deploy/compose.yaml" "$HOST:$DEST/compose.yaml"
ssh "$HOST" "cd $DEST && docker compose up -d --build --remove-orphans && docker compose ps"
echo "Dashboard: http://${HOST#*@}:8090"
