#!/bin/bash
set -e

# Backup del mundo/saves (tar.gz fechado, rota los más viejos).
# Para cron:
#   0 4 * * * /ruta/al/repo/scripts/backup-world.sh >> /var/log/pz-backup.log 2>&1
# shortcut: tar en caliente puede capturar un save a medias, parar el servidor si se necesita integridad total.
COMPOSE_DIR="$(cd "$(dirname "$0")/.." && pwd)"
DATA_ROOT="${PZ_DATA_ROOT:-}"
if [ -z "$DATA_ROOT" ] && [ -f "$COMPOSE_DIR/.env" ]; then
    DATA_ROOT=$(grep -E '^PZ_DATA_ROOT=' "$COMPOSE_DIR/.env" | tail -1 | cut -d= -f2- | tr -d '\r')
fi
DATA_ROOT="${DATA_ROOT:-./data/project-zomboid}"
if [[ "$DATA_ROOT" != /* ]]; then
    DATA_ROOT="$COMPOSE_DIR/${DATA_ROOT#./}"
fi
DATA_DIR="$DATA_ROOT/server-data"
SAVES_DIR="$DATA_DIR/Saves"
BACKUP_DIR="${PZ_BACKUP_DIR:-$COMPOSE_DIR/backups}"
KEEP="${PZ_BACKUP_KEEP:-7}"

if [ ! -d "$SAVES_DIR" ]; then
    echo "No existe $SAVES_DIR"
    exit 1
fi

mkdir -p "$BACKUP_DIR"
FILE="$BACKUP_DIR/world-$(date +%Y%m%d-%H%M%S).tar.gz"
tar -czf "$FILE" -C "$DATA_DIR" Saves
echo "Backup creado: $FILE"
ls -1t "$BACKUP_DIR"/world-*.tar.gz 2>/dev/null | tail -n +$((KEEP + 1)) | xargs -r rm --
