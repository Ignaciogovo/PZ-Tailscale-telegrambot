# Project Zomboid + Tailscale + Telegram Bot

Servidor dedicado de Project Zomboid (Build 42) accesible desde cualquier lugar
sin port-forwarding, y administrable desde el móvil vía Telegram.

## Requisitos

- Docker + Docker Compose
- Cuenta de Tailscale (plan gratuito suficiente)
- Un bot de Telegram (crearlo con @BotFather)
- `jq` opcional (lo usa `scripts/reset-server.sh` si está instalado)

## Paso 1: Configurar

```bash
git clone <url-del-repo>
cd <carpeta-del-repo>
cp .env.example .env
```

Edita `.env`. Como mínimo cambia las credenciales:

| Variable | Qué poner |
|----------|-----------|
| `RCON_PASSWORD` | Contraseña RCON del servidor (cámbiala) |
| `ADMIN_PASSWORD` | Contraseña del administrador (cámbiala) |
| `TELEGRAM_BOT_TOKEN` | Token que te da @BotFather |
| `TELEGRAM_CHAT_ID` | Tu ID de chat de Telegram (ver abajo) |

El resto de variables tienen valores por defecto razonables:

| Variable | Default | Descripción |
|----------|---------|-------------|
| `PUID` / `PGID` | `1000` | UID/GID del host propietario de los archivos |
| `MEMORY_XMX_GB` / `MEMORY_XMS_GB` | `4` / `2` | Memoria de la JVM |
| `PZ_MEM_LIMIT` | `5g` | Límite de RAM del contenedor (debe superar `MEMORY_XMX_GB`) |
| `SERVER_NAME` | `server-zomboid` | Nombre interno del servidor |
| `DEFAULT_PORT` / `UDP_PORT` | `16261` / `16262` | Puertos de juego |
| `RCON_PORT` | `27015` | Puerto RCON |
| `MAX_PLAYERS` | `8` | Máximo de jugadores |
| `TZ` | `UTC` | Zona horaria (ej. `Europe/Madrid`) |
| `TAILSCALE_HOSTNAME` | `project-zomboid` | Nombre del servidor en tu tailnet |
| `PZ_CONTAINER_NAME` | `project-zomboid` | Nombre del contenedor de PZ |
| `TELEGRAM_ADMIN_IDS` | vacío | Opcional: IDs de usuario autorizados (separados por coma) |

### Obtener tu `TELEGRAM_CHAT_ID`

1. Crea un bot con @BotFather y copia el token en `TELEGRAM_BOT_TOKEN`.
2. Envía cualquier mensaje a tu bot.
3. Abre `https://api.telegram.org/bot<TOKEN>/getUpdates` y busca el valor de
   `chat.id` (o usa un bot como @userinfobot).

Usa el bot en un chat privado. Si lo vas a usar en un grupo, define
`TELEGRAM_ADMIN_IDS` con tu ID de usuario para que solo tú puedas administrar.

## Paso 2: Arrancar Tailscale

```bash
docker compose up -d tailscale
docker compose logs -f tailscale
```

Abre la URL de autenticación que aparece en los logs, inicia sesión con tu
cuenta de Tailscale y acepta. El estado queda guardado en
`./data/project-zomboid/tailscale`.

## Paso 3: Arrancar el servidor

```bash
docker compose up -d
```

Arrancan Project Zomboid, el bot de Telegram y el proxy de Docker.

## Paso 4: Verificar

```bash
docker compose ps
docker compose logs -f projectzomboid
```

Cuando aparezca `*** SERVER STARTED ***`, el servidor está listo.

## Conectarse desde el cliente

1. Instala Tailscale en tu equipo (y en el de tus amigos) e inicia sesión en la
   misma tailnet. Invita a tus amigos desde
   https://login.tailscale.com/admin/machines.
2. Obtén la IP del servidor:

   ```bash
   docker compose exec tailscale tailscale ip -4
   ```

3. En Project Zomboid, conecta a `<IP-Tailscale>:<DEFAULT_PORT>`.
   Si tienes MagicDNS activo también puedes usar
   `<TAILSCALE_HOSTNAME>:<DEFAULT_PORT>`.

## Uso diario

| Acción | Comando |
|--------|---------|
| Ver estado | `docker compose ps` |
| Ver logs | `docker compose logs -f projectzomboid` |
| Apagar | `docker compose stop projectzomboid` |
| Reiniciar | `docker compose restart projectzomboid` |
| Reiniciar mundo/personajes | `./scripts/reset-server.sh` |
| Diagnóstico de conexiones Tailscale | `./scripts/diagnostico-vpn.sh [dispositivo|email]` |
| Backup del mundo | `./scripts/backup-world.sh` (rota los últimos 7 en `backups/`) |
| Forzar AntiCheat*=0 | `./scripts/fix-anticheat.sh` |
| Tests | `python3 -m unittest discover -s tests` |

Los tests usan solo la librería estándar (`unittest`). De forma opcional se
puede usar `pytest` tras instalar las dependencias de desarrollo:
`python3 -m pip install --group dev` y `python3 -m pytest`.

## Admin vía Telegram

Con `/start` el bot muestra un menú para:

- Ver estado del servidor
- Listar jugadores y usuarios registrados
- Kickear, banear y desbanear jugadores
- Cambiar roles y eliminar usuarios de la whitelist
- Arrancar, apagar y reiniciar el servidor
- Guardar la partida

Comandos:

- `/start` — abre el menú
- `/logs` — últimas líneas de log del servidor
- `/servermsg <texto>` — anuncio a los jugadores conectados
- `/help` — lista de comandos

## Apagado automático por inactividad

Opcional y desactivado por defecto. Si se activa
(`SERVER_IDLE_SHUTDOWN_ENABLED=true`), el bot apaga el servidor de forma
ordenada tras `SERVER_IDLE_SHUTDOWN_MINUTES` minutos sin jugadores y avisa por
Telegram. Ver detalles en `docs/configuracion.md`.

## Seguridad

- **Tailscale**: no hay puertos expuestos a Internet.
- **Proxy Docker**: solo permite `_ping`, RCON y las operaciones
  `json/logs/start/stop/restart` sobre el contenedor de PZ. Cualquier otra ruta
  o contenedor devuelve 403.
- **Bot**: corre como usuario no-root y valida todos los inputs.
- **RCON**: lista blanca de comandos y validación de parámetros.
- **Red interna**: bot y proxy comparten una red aislada de Tailscale.

## Estructura

```
├── docker-compose.yml    ← 4 servicios
├── pyproject.toml        ← metadatos Python y configuración de tests
├── .env.example          ← plantilla de configuración
├── scripts/
│   ├── reset-server.sh   ← reiniciar mundo/personajes
│   ├── diagnostico-vpn.sh ← diagnóstico Tailscale/PZ
│   ├── backup-world.sh   ← backup rotado de los saves
│   └── fix-anticheat.sh  ← forzar AntiCheat*=0 en el .ini
├── bot/                  ← Telegram bot
│   └── .dockerignore     ← excluye cachés del build
├── proxy/                ← Docker socket proxy
├── tests/                ← tests unitarios
├── pz-docker/            ← copia de referencia del upstream (no usada por Compose)
└── docs/
    ├── configuracion.md
    ├── troubleshooting.md
    ├── arquitectura.md
    └── PROPUESTA_AUTO_SHUTDOWN_INACTIVIDAD.md
```

## Créditos

Basado en [indifferentbroccoli/projectzomboid-server-docker](https://github.com/indifferentbroccoli/projectzomboid-server-docker).
