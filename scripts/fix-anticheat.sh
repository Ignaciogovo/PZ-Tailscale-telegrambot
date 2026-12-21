#!/bin/bash
set -e

# Fuerza AntiCheat*=0 en el .ini del servidor. PZ resetea estos valores a 2 al
# arrancar; ejecutar después de arrancar el servidor (o parado y reiniciar).
COMPOSE_DIR="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="$COMPOSE_DIR/.env"
COMPOSE_FILE="$COMPOSE_DIR/docker-compose.yml"

SERVER_NAME=""
if [ -f "$ENV_FILE" ]; then
    SERVER_NAME=$(grep -E '^SERVER_NAME=' "$ENV_FILE" | tail -1 | cut -d= -f2- | tr -d '\r')
fi
SERVER_NAME="${SERVER_NAME:-server-zomboid}"

DATA_LINE=$(grep -m1 'server-data:/project-zomboid-config' "$COMPOSE_FILE" 2>/dev/null | sed 's/^ *- //' | sed 's/:.*//' || true)
DATA_DIR="${DATA_LINE:-./data/project-zomboid/server-data}"
if [[ "$DATA_DIR" != /* ]]; then
    DATA_DIR="$COMPOSE_DIR/${DATA_DIR#./}"
fi

INI="$DATA_DIR/Server/$SERVER_NAME.ini"
if [ ! -f "$INI" ]; then
    echo "No se encontró $INI"
    exit 1
fi

cp "$INI" "$INI.bak-$(date +%Y%m%d-%H%M%S)"
TMP=$(mktemp)
changed=0
while IFS= read -r line || [ -n "$line" ]; do
    if [[ "$line" =~ ^AntiCheat[A-Za-z]+= ]] && [[ "$line" != *"=0" ]]; then
        line="${line%%=*}=0"
        changed=$((changed + 1))
    fi
    echo "$line"
done < "$INI" > "$TMP"
mv "$TMP" "$INI"
echo "AntiCheat*=0 aplicado en $SERVER_NAME.ini ($changed claves cambiadas)."
