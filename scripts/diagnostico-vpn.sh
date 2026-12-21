#!/bin/bash
set -e

echo "========================================="
echo "  DIAGNOSTICO VPN / TAILSCALE + PZ"
echo "========================================="

# --- Detectar docker-compose.yml ---
COMPOSE_FILE=""
for CANDIDATE in \
    "$(pwd)/docker-compose.yml" \
    "$(dirname "$0")/../docker-compose.yml"; do
    if [ -f "$CANDIDATE" ]; then
        COMPOSE_FILE="$CANDIDATE"
        break
    fi
done

if [ -z "$COMPOSE_FILE" ]; then
    echo "No se encontro docker-compose.yml en:"
    echo "  $(pwd)/docker-compose.yml"
    echo "  $(dirname "$0")/../docker-compose.yml"
    exit 1
fi

COMPOSE_DIR="$(dirname "$COMPOSE_FILE")"
ENV_FILE="$COMPOSE_DIR/.env"

env_get() {
    local key="$1" default="$2" value=""
    if [ -f "$ENV_FILE" ]; then
        value=$(grep -E "^${key}=" "$ENV_FILE" | tail -1 | cut -d= -f2- | tr -d '\r')
    fi
    echo "${value:-$default}"
}

TAILSCALE_HOSTNAME="${TAILSCALE_HOSTNAME:-$(env_get TAILSCALE_HOSTNAME project-zomboid)}"
DEFAULT_PORT="${DEFAULT_PORT:-$(env_get DEFAULT_PORT 16261)}"

# --- Ruta de datos del servidor ---
DATA_DIR="${PZ_DATA_DIR:-}"
if [ -z "$DATA_DIR" ]; then
    DATA_LINE=$(grep -m1 'server-data:/project-zomboid-config' "$COMPOSE_FILE" | sed 's/^ *- //' | sed 's/:.*//')
    if [ -z "$DATA_LINE" ]; then
        DATA_LINE="./data/project-zomboid/server-data"
    fi
    if [[ "$DATA_LINE" = /* ]]; then
        DATA_DIR="$DATA_LINE"
    else
        DATA_DIR="$COMPOSE_DIR/${DATA_LINE#./}"
    fi
fi

# --- Argumento opcional: nombre del dispositivo o email ---
ARG="${1:-}"

# --- 0. IP del servidor en Tailscale ---
echo ""
echo "== 0. IP del servidor en Tailscale =="
SERVER_IP=$(docker compose -f "$COMPOSE_FILE" exec -T tailscale tailscale ip -4 2>/dev/null | head -1 || true)

if [ -n "$SERVER_IP" ]; then
    echo "  IP del servidor: $SERVER_IP"
    echo "  Hostname Tailscale: $TAILSCALE_HOSTNAME"
    echo ""
    echo "  DIRECCION A USAR EN PZ (copiar y enviar al amigo):"
    echo "    Opcion A (IP directa, funciona siempre):"
    echo "      $SERVER_IP:$DEFAULT_PORT"
    echo "    Opcion B (hostname, requiere MagicDNS activo):"
    echo "      $TAILSCALE_HOSTNAME:$DEFAULT_PORT"
else
    echo "  No se pudo obtener la IP del servidor."
    echo "  Ejecuta 'docker compose exec tailscale tailscale status' manualmente."
fi

# --- 1. Dispositivos en la tailnet ---
echo ""
echo "== 1. Dispositivos en la tailnet =="
if [ -n "$ARG" ] && echo "$ARG" | grep -q "@"; then
    echo "  Filtrando por email: $ARG"
    echo ""
    echo "  --- Resultado ---"
    MATCH=$(docker compose -f "$COMPOSE_FILE" exec -T tailscale tailscale status 2>&1 | grep -i "$ARG" || true)
    if [ -z "$MATCH" ]; then
        echo "  [!] DISPOSITIVO NO ENCONTRADO con email: $ARG"
        echo "      El amigo NO esta en tu tailnet. Posibles causas:"
        echo "      - Se creo su propia cuenta/tailnet en vez de aceptar tu invitacion"
        echo "      - Se logueo con un email distinto al que invitaste"
        echo "      Solucion: que se desloguee y entre con la cuenta invitada,"
        echo "      o invitalo desde https://login.tailscale.com/admin/machines"
    else
        echo "$MATCH"
        FRIEND_IP=$(echo "$MATCH" | awk '{print $1}')
        FRIEND_HOST=$(echo "$MATCH" | awk '{print $2}')
        FRIEND_STATE=$(echo "$MATCH" | awk '{print $4}')
        echo ""
        echo "  IP del amigo: $FRIEND_IP"
        echo "  Hostname:     $FRIEND_HOST"
        echo "  Estado:       $FRIEND_STATE"
        if [ "$FRIEND_STATE" = "offline" ] || [ "$FRIEND_STATE" = "-" ]; then
            echo "  [!] Su dispositivo aparece OFFLINE → su cliente Tailscale no esta conectado"
        else
            echo "  [OK] Su dispositivo aparece ONLINE"
        fi
    fi
    DEV=""
else
    docker compose -f "$COMPOSE_FILE" exec -T tailscale tailscale status 2>&1
    DEV="$ARG"
fi

# --- 2. Ping al dispositivo del amigo ---
if [ -n "$DEV" ]; then
    echo ""
    echo "== 2. Ping al dispositivo: $DEV =="
    docker compose -f "$COMPOSE_FILE" exec -T tailscale tailscale ping "$DEV" 2>&1
else
    echo ""
    echo "== 2. Ping al amigo =="
    if [ -n "${FRIEND_HOST:-}" ]; then
        echo "  Ping a $FRIEND_HOST:"
        docker compose -f "$COMPOSE_FILE" exec -T tailscale tailscale ping "$FRIEND_HOST" 2>&1
    else
        echo "  (omitido — pasar nombre o email del amigo como argumento)"
        echo "  Uso: $0 <nombre-dispositivo>"
        echo "  Uso: $0 <email@ejemplo.com>"
    fi
fi

# --- 3. Conexiones recientes en PZ (ultimos 60 min) ---
echo ""
echo "== 3. Conexiones recientes en PZ (ultimos 60 min) =="
if [ -n "${FRIEND_IP:-}" ]; then
    echo "  (filtrando por IP del amigo: $FRIEND_IP)"
    docker compose -f "$COMPOSE_FILE" logs projectzomboid --since 60m 2>&1 \
        | grep -iE "connectionmanager|connected|disconnect|Connection refused|Connection denied" \
        | grep -i "$FRIEND_IP" \
        | tail -20 \
        || echo "  [!] No hay conexiones desde la IP $FRIEND_IP en los ultimos 60 min"
    echo ""
    echo "  Todas las conexiones recientes (sin filtrar):"
fi
docker compose -f "$COMPOSE_FILE" logs projectzomboid --since 60m 2>&1 \
    | grep -iE "connectionmanager|connected|disconnect|Connection refused|Connection denied" \
    | tail -40 \
    || echo "(sin resultados)"

# --- 4. Historico de conexiones en logs de PZ ---
echo ""
echo "== 4. Historico de conexiones en logs de PZ =="
if [ -n "${FRIEND_IP:-}" ]; then
    echo "  (filtrando por IP del amigo: $FRIEND_IP)"
    grep -h -r -i "ConnectionManager" "$DATA_DIR/Logs/" 2>/dev/null \
        | grep -v AdvancedAnimator \
        | grep "$FRIEND_IP" \
        | tail -10 \
        || echo "  [!] Nunca ha habido conexion desde $FRIEND_IP"
    echo ""
    echo "  Ultimas conexiones (todas):"
fi
grep -h -r -i "ConnectionManager" "$DATA_DIR/Logs/" 2>/dev/null \
    | grep -v AdvancedAnimator \
    | tail -20 \
    || echo "(sin resultados)"

# --- 5. Logs de Tailscale ---
echo ""
echo "== 5. Logs de Tailscale (ultimas 50 lineas) =="
docker compose -f "$COMPOSE_FILE" logs tailscale --tail 50 2>&1 | tail -50

# --- 6. Mods del servidor ---
echo ""
echo "== 6. Mods cargados en el servidor =="
grep "^Mods=" "$DATA_DIR/Server/"*.ini 2>/dev/null \
    | sed 's/;/\n/g' | sed 's/Mods=//' | sed '/^$/d' \
    || echo "(no se pudo leer)"

# --- 7. Instrucciones para el amigo ---
echo ""
echo "========================================="
echo "  PASOS PARA EL AMIGO (enviarle esto)"
echo "========================================="
if [ -n "${SERVER_IP:-}" ]; then
    echo "  1. Abre tu cliente de Tailscale"
    echo "     - Debes ver '$TAILSCALE_HOSTNAME' en tu lista de dispositivos"
    echo "     - Si NO lo ves: estas en otra tailnet. Deslogueate y entra con"
    echo "       la cuenta que te invitaron."
    echo ""
    echo "  2. Abre cmd o PowerShell y ejecuta:"
    echo "     tailscale ping $SERVER_IP"
    echo "     (si sale 'pong' → la VPN funciona bien)"
    echo ""
    echo "  3. En Project Zomboid, conecta a:"
    echo "     $SERVER_IP:$DEFAULT_PORT"
    echo "     (usa esta IP, NO el nombre '$TAILSCALE_HOSTNAME')"
    echo ""
    echo "  4. Si sigue sin funcionar: prueba con el nombre"
    echo "     $TAILSCALE_HOSTNAME:$DEFAULT_PORT"
    echo "     (si con IP funciona pero con nombre no → MagicDNS desactivado)"
else
    echo "  1. Abre tu cliente de Tailscale"
    echo "     - Debes ver '$TAILSCALE_HOSTNAME' en tu lista de dispositivos"
    echo "     - Si NO lo ves: estas en otra tailnet"
    echo ""
    echo "  2. Abre cmd o PowerShell y ejecuta:"
    echo "     tailscale ping $TAILSCALE_HOSTNAME"
    echo ""
    echo "  3. En Project Zomboid, conecta a:"
    echo "     $TAILSCALE_HOSTNAME:$DEFAULT_PORT"
    echo "     o la IP 100.x del servidor si la conoces"
fi

echo ""
echo "========================================="
echo "  INTERPRETACION RAPIDA"
echo "========================================="
echo " (1) Dispositivo ausente: no esta en tu tailnet → cuenta equivocada"
echo " (1) offline: su cliente Tailscale no esta conectado"
echo " (2) sin pong: su firewall/antivirus bloquea Tailscale"
echo " (3)/(4) su IP 100.x ausente: nunca llego a PZ → problema Tailscale"
echo " Todo OK pero no entra: que use la IP directa, no el hostname"
echo "========================================="
