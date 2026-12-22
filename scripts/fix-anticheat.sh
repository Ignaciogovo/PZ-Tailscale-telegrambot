#!/bin/bash
set -e

# Fuerza AntiCheat*=0 en el .ini del servidor. PZ resetea estos valores a 2 al
# arrancar; ejecutar después de arrancar el servidor (o parado y reiniciar).
COMPOSE_DIR="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="$COMPOSE_DIR/.env"

SERVER_NAME=""
if [ -f "$ENV_FILE" ]; then
    SERVER_NAME=$(grep -E '^SERVER_NAME=' "$ENV_FILE" | tail -1 | cut -d= -f2- | tr -d '\r')
fi
SERVER_NAME="${SERVER_NAME:-server-zomboid}"

DATA_ROOT="${PZ_DATA_ROOT:-}"
if [ -z "$DATA_ROOT" ] && [ -f "$ENV_FILE" ]; then
    DATA_ROOT=$(grep -E '^PZ_DATA_ROOT=' "$ENV_FILE" | tail -1 | cut -d= -f2- | tr -d '\r')
fi
DATA_ROOT="${DATA_ROOT:-./data/project-zomboid}"
if [[ "$DATA_ROOT" != /* ]]; then
    DATA_ROOT="$COMPOSE_DIR/${DATA_ROOT#./}"
fi
DATA_DIR="$DATA_ROOT/server-data"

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
