# Project Zomboid + Tailscale + Telegram Bot

Servidor dedicado de Project Zomboid (Build 42) accesible desde cualquier lugar
sin port-forwarding, administrable desde el móvil vía Telegram.

## Requisitos

- Docker Engine + Docker Compose v2 (`docker compose version`).
- Linux x86_64/amd64. La imagen del servidor de Project Zomboid es `amd64`; en
  ARM/Apple Silicon puede funcionar por emulación, pero no está soportado.
- Cuenta de Tailscale (el plan gratuito es suficiente).
- RAM y disco suficientes para la JVM y el servidor (8 GB de RAM y varios GB
  libres de disco como referencia; ajusta `MEMORY_XMX_GB` y `PZ_MEM_LIMIT`).
- Un bot de Telegram (se crea con @BotFather).
- `bash` para los scripts de `scripts/`.

## Instalación

### Paso 1: Configurar

```bash
git clone https://github.com/Ignaciogovo/PZ-Tailscale-telegrambot.git
cd PZ-Tailscale-telegrambot
cp .env.example .env
chmod 600 .env
```

Edita `.env`. Como mínimo cambia las credenciales y los datos de Telegram:

| Variable | Qué poner |
|----------|-----------|
| `RCON_PASSWORD` | Contraseña RCON del servidor (cámbiala) |
| `ADMIN_PASSWORD` | Contraseña del administrador (cámbiala) |
| `TELEGRAM_BOT_TOKEN` | Token que te da @BotFather |
| `TELEGRAM_CHAT_ID` | Tu ID de chat de Telegram (ver abajo) |

No dejes `CHANGEME` en las contraseñas ni vacías las variables de Telegram: el
bot se arranca siempre con `docker compose up -d`.

El resto de variables tienen valores por defecto razonables:

| Variable | Default | Descripción |
|----------|---------|-------------|
| `PUID` / `PGID` | `1000` | UID/GID del host propietario de los archivos |
| `MEMORY_XMX_GB` / `MEMORY_XMS_GB` | `4` / `2` | Memoria de la JVM |
| `PZ_MEM_LIMIT` | `5g` | Límite de RAM del contenedor (debe superar `MEMORY_XMX_GB`) |
| `VM_ARGS` | vacío | Argumentos extra de la JVM |
| `ADMIN_USERNAME` | `admin` | Usuario administrador del servidor |
| `UPDATE_ON_START` | `true` | Actualizar el servidor al arrancar |
| `SERVER_BRANCH` | vacío | Rama de Steam del servidor (vacío = estable) |
| `SERVER_NAME` | `server-zomboid` | Nombre interno del servidor |
| `DEFAULT_PORT` / `UDP_PORT` | `16261` / `16262` | Puertos de juego |
| `RCON_PORT` | `27015` | Puerto RCON |
| `MAX_PLAYERS` | `8` | Máximo de jugadores |
| `STEAM_VAC` / `USE_STEAM` | `true` / `true` | Integración con Steam |
| `TZ` | `UTC` | Zona horaria (ej. `Europe/Madrid`) |
| `TAILSCALE_HOSTNAME` | `project-zomboid` | Nombre del servidor en tu tailnet |
| `PZ_CONTAINER_NAME` | `project-zomboid` | Nombre del contenedor de PZ |
| `PZ_DATA_ROOT` | `./data/project-zomboid` | Carpeta de datos persistentes (relativa al repo o absoluta) |
| `TELEGRAM_ADMIN_IDS` | vacío | Opcional: IDs de usuario autorizados, separados por coma |
| `SERVER_IDLE_SHUTDOWN_ENABLED` | `false` | Activa el apagado por inactividad |
| `SERVER_IDLE_SHUTDOWN_MINUTES` | `30` | Minutos sin jugadores antes de apagar (5-1440) |
| `SERVER_IDLE_CHECK_SECONDS` | `60` | Segundos entre comprobaciones (15-600) |

#### Telegram

El bot de Telegram se arranca siempre con `docker compose up -d`; si faltan
`TELEGRAM_BOT_TOKEN` o `TELEGRAM_CHAT_ID`, Compose muestra un error al
arrancar. Para configurarlo:

1. Crea un bot con @BotFather y copia el token en `TELEGRAM_BOT_TOKEN`.
2. Envía cualquier mensaje a tu bot.
3. Abre `https://api.telegram.org/bot<TOKEN>/getUpdates` y busca el valor de
   `chat.id` (o usa un bot como @userinfobot). Ponlo en `TELEGRAM_CHAT_ID`.

Usa el bot en un chat privado. Si lo vas a usar en un grupo, define
`TELEGRAM_ADMIN_IDS` con tu ID de usuario para que solo tú puedas administrar.

#### Ubicación de los datos

Por defecto los datos persistentes se guardan en `./data/project-zomboid/`:

- `${PZ_DATA_ROOT}/tailscale/` — estado de Tailscale.
- `${PZ_DATA_ROOT}/server-files/` — archivos del servidor de PZ.
- `${PZ_DATA_ROOT}/server-data/` — configuración, mundo y base de datos.

Para moverlos (por ejemplo, a otro disco), cambia `PZ_DATA_ROOT` en `.env` a
la ruta deseada, relativa al repo o absoluta (`/srv/pz-data`). Los scripts de
`scripts/` leen la misma variable automáticamente. Si usas una ruta relativa
personalizada dentro del repo, añádela también a `.gitignore`.

### Paso 2: Arrancar Tailscale

```bash
docker compose up -d tailscale
docker compose logs -f tailscale
```

Abre la URL de autenticación que aparece en los logs, inicia sesión con tu
cuenta de Tailscale y acepta. El estado queda guardado en
`$PZ_DATA_ROOT/tailscale` (por defecto `./data/project-zomboid/tailscale`).
Pulsa `Ctrl+C` para salir de los logs.

### Paso 3: Arrancar el servidor

```bash
docker compose up -d
```

Arranca los 4 servicios: `tailscale`, `projectzomboid`, `docker-socket-proxy`
y `telegram-bot`.

> La primera vez, el servidor descarga e instala Project Zomboid y puede tardar
> varios minutos. Consulta el progreso con `docker compose logs -f projectzomboid`.

### Paso 4: Verificar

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
| Ver logs del servidor | `docker compose logs -f projectzomboid` |
| Ver logs del bot | `docker compose logs -f telegram-bot` |
| Apagar el servidor | `docker compose stop projectzomboid` |
| Reiniciar el servidor | `docker compose restart projectzomboid` |
| Reiniciar mundo/personajes | `./scripts/reset-server.sh` |
| Diagnóstico de conexiones Tailscale | `./scripts/diagnostico-vpn.sh [dispositivo|email]` |
| Backup del mundo | `./scripts/backup-world.sh` (rota los últimos 7 en `backups/`) |
| Forzar AntiCheat*=0 | `./scripts/fix-anticheat.sh` |
| Tests | `python3 -m unittest discover -s tests` |

Los tests usan solo la librería estándar (`unittest`). De forma opcional se
puede usar `pytest` (`python3 -m pip install pytest` y `python3 -m pytest`).

## Documentación

- [Configuración](docs/configuracion.md): variables, mods y memoria.
- [Arquitectura](docs/arquitectura.md): servicios, red y seguridad.
- [Troubleshooting](docs/troubleshooting.md): problemas frecuentes y solución.

## Administración vía Telegram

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

## Mantenimiento

Las versiones se publican como tags de Git (`v1.0.0`, ...). El
`docker-compose.yml` de cada tag fija las versiones de las imágenes de Docker.

### Antes de actualizar

- Haz un backup del mundo:

  ```bash
  ./scripts/backup-world.sh
  ```

- Revisa el `CHANGELOG.md` de la versión destino.
- `.env` y los datos de `PZ_DATA_ROOT` (por defecto `./data/project-zomboid/`)
  no están versionados y se conservan al cambiar de tag.
- Si hay cambios locales sin commitear, `git checkout` fallará; guárdalos o
  descártalos antes.

### Actualizar el repositorio

```bash
git status
git fetch --all --tags --prune
```

`git fetch` solo descarga commits, ramas y tags nuevos; no modifica los
archivos de tu copia hasta hacer `checkout` o `pull`.

- **Despliegue por versión (recomendado)**:
  ```bash
  git checkout v1.0.0          # sustituir por el tag deseado
  ```
- **Si trabajas sobre una rama** (`master` o `develop`):
  ```bash
  git pull --ff-only
  ```

Si `git checkout` falla por cambios locales, revísalos con `git status` y
guárdalos o descártalos. No uses `git reset --hard` salvo que quieras
descartarlos a propósito (`.env` y la carpeta de datos no están versionados y
no se borran).

### Ver versiones disponibles

```bash
git tag --list 'v*' --sort=-v:refname
```

Los tags deben estar publicados en el remoto para que `git fetch --all --tags`
los descargue.

### Actualizar o cambiar de versión

```bash
docker compose down
git fetch --tags
git checkout v1.0.0          # o la versión deseada
docker compose up -d --build
```

`--build` reconstruye `telegram-bot` y `docker-socket-proxy` con el código de
ese tag. Las imágenes de Tailscale y Project Zomboid se descargan en el tag y
digest fijados en el `docker-compose.yml` de esa versión.

### Volver a una versión anterior

Repite los mismos pasos con el tag anterior:

```bash
docker compose down
git checkout v1.0.0          # sustituir por la versión anterior
docker compose up -d --build
```

Si el mundo se actualizó y hay problemas de compatibilidad, restaura el backup
correspondiente como se explica en la sección Backup y restauración.

### Actualizar solo Tailscale o Project Zomboid

Estas dos imágenes están fijadas por tag y digest en `docker-compose.yml` para
que una actualización de `latest` no cambie el servidor por sorpresa:

- `tailscale/tailscale:v1.104.7@sha256:...`
- `indifferentbroccoli/projectzomboid-server-docker:v1.3.1@sha256:...`

Para actualizarlas sin cambiar de versión del proyecto:

1. Revisa las notas de la nueva versión del proyecto correspondiente y anota
   su tag y digest.
2. Sustituye la línea `image:` correspondiente en `docker-compose.yml`.
3. Aplica los cambios:

   ```bash
   docker compose pull
   docker compose up -d
   ```

Los datos en `PZ_DATA_ROOT` no se tocan.

## Backup y restauración

```bash
./scripts/backup-world.sh
```

Crea un `backups/world-AAAAMMDD-HHMMSS.tar.gz` con la carpeta `Saves` y rota
los últimos 7. Para restaurar uno:

```bash
docker compose stop projectzomboid
tar -xzf backups/world-AAAAMMDD-HHMMSS.tar.gz -C ./data/project-zomboid/server-data
docker compose start projectzomboid
```

Si cambiaste `PZ_DATA_ROOT`, sustituye `./data/project-zomboid` por tu ruta.

## Desinstalar

```bash
docker compose down
```

Detiene y elimina los contenedores y la red, pero conserva los datos de
`PZ_DATA_ROOT` (por defecto `./data/project-zomboid/`) y `./backups/`. Borra
esas carpetas a mano si también quieres eliminar el mundo y los backups.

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
├── docker-compose.yml    ← 4 servicios de Compose
├── pyproject.toml        ← metadatos Python y configuración de tests
├── .env.example          ← plantilla de configuración
├── LICENSE               ← licencia MIT
├── CHANGELOG.md          ← historial de versiones
├── scripts/
│   ├── reset-server.sh   ← reiniciar mundo/personajes
│   ├── diagnostico-vpn.sh ← diagnóstico Tailscale/PZ
│   ├── backup-world.sh   ← backup rotado de los saves
│   └── fix-anticheat.sh  ← forzar AntiCheat*=0 en el .ini
├── bot/                  ← Telegram bot
│   └── .dockerignore     ← excluye cachés del build
├── proxy/                ← Docker socket proxy
│   └── .dockerignore
├── tests/                ← tests unitarios
└── docs/
    ├── configuracion.md
    ├── troubleshooting.md
    └── arquitectura.md
```

## Licencia

Distribuido bajo licencia MIT. Ver [LICENSE](LICENSE).

Copyright (c) 2026 Ignaciogovo.

Las imágenes de Docker y dependencias externas mantienen sus propias
licencias.

## Créditos

Este proyecto usa la imagen Docker de
[indifferentbroccoli/projectzomboid-server-docker](https://github.com/indifferentbroccoli/projectzomboid-server-docker),
mantenida por indifferentbroccoli y distribuida bajo su propia licencia
(GPL-3.0). Su código no está incluido en este repositorio.
