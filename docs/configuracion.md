# Configuración

## Variables de entorno

Ver [documentación upstream](https://github.com/indifferentbroccoli/projectzomboid-server-docker#environment-variables) para la lista completa.

Variables principales en `.env`:

- `MEMORY_XMX_GB` / `MEMORY_XMS_GB` — memoria de la JVM
- `PZ_MEM_LIMIT` — límite de RAM del contenedor Docker (debe superar `MEMORY_XMX_GB`)
- `ADMIN_PASSWORD` / `RCON_PASSWORD` — credenciales
- `SERVER_NAME` — nombre interno del servidor
- `MAX_PLAYERS` — máximo de jugadores
- `DEFAULT_PORT` / `UDP_PORT` — puertos de juego
- `TZ` — zona horaria
- `TAILSCALE_HOSTNAME` — hostname del contenedor Tailscale
- `PZ_CONTAINER_NAME` — nombre del contenedor de Project Zomboid
- `PZ_DATA_ROOT` — carpeta de datos persistentes (por defecto `./data/project-zomboid`; relativa al repo o absoluta)

Telegram (obligatorio para el bot):

- `TELEGRAM_BOT_TOKEN` — token de @BotFather
- `TELEGRAM_CHAT_ID` — chat(s) autorizado(s), separados por coma
- `TELEGRAM_ADMIN_IDS` — opcional; IDs de usuario autorizados (recomendado en grupos)

## Apagado por inactividad

El bot puede apagar el servidor si pasa un tiempo sin jugadores conectados.
Se controla con estas variables en `.env` (ver `.env.example`):

| Variable | Defecto | Descripción |
|---|---|---|
| `SERVER_IDLE_SHUTDOWN_ENABLED` | `false` | `true` activa el apagado automático |
| `SERVER_IDLE_SHUTDOWN_MINUTES` | `30` | Minutos sin jugadores antes de apagar (5-1440) |
| `SERVER_IDLE_CHECK_SECONDS` | `60` | Segundos entre comprobaciones (15-600) |

Cómo funciona:

- Cada `SERVER_IDLE_CHECK_SECONDS` comprueba el contenedor y los jugadores
  por RCON. Si el servidor no está sano, RCON falla o la respuesta no es
  válida, **no apaga** y reinicia el contador.
- Al llegar a los minutos configurados espera 30 s, vuelve a comprobar
  jugadores, ejecuta `save` y hace una última comprobación antes de pedir el
  apagado ordenado (`stop`). Si algo falla, no apaga.
- Tras el apagado verifica que el contenedor quedó parado y notifica por
  Telegram a `TELEGRAM_CHAT_ID` (solo al apagar o si hay error). En la imagen
  actual el apagado ordenado por SIGTERM termina con `ExitCode` 143; un 137
  indica SIGKILL (parada forzada) y se registra como warning.
- Tras un error espera un periodo completo antes de reintentar. Nunca usa
  `kill`.
- El estado vive en memoria: si el bot se reinicia, la cuenta empieza de cero.
- Si un jugador entra entre la última comprobación y el `stop`, puede ser
  desconectado. Es una limitación aceptada: PZ no permite bloquear el acceso
  por RCON.
- Los valores inválidos desactivan el monitor y registran un error al arrancar.

Tras cambiar `.env` hay que recrear el bot:

```bash
docker compose up -d telegram-bot
```

## Archivos de configuración

Se generan automáticamente en `${PZ_DATA_ROOT}/server-data/Server/` (por
defecto `./data/project-zomboid/server-data/Server/`):

### `<SERVER_NAME>.ini`

Configuración principal: puertos, contraseñas, mods, opciones de juego.

### `<SERVER_NAME>_SandboxVars.lua`

Configuración del mundo: zombis, loot, clima, etc.

Se editan directamente mientras el servidor está detenido.

## Mods

### Cómo funcionan

La imagen de indifferentbroccoli **NO tiene variables de entorno para mods**.

Los mods se configuran **manualmente** editando
`${PZ_DATA_ROOT}/server-data/Server/<SERVER_NAME>.ini` (por defecto
`./data/project-zomboid/server-data/Server/<SERVER_NAME>.ini`):

```ini
Mods=FrameworkMod;GameplayMod
WorkshopItems=1234567890;2345678901
DoLuaChecksum=false
```

Los frameworks o librerías deben ir primero en ambas listas, antes de los mods
que dependen de ellos.

Algunos mods requieren `DoLuaChecksum=false`; consulta la documentación del mod.
Sin esa clave, los clientes pueden ser expulsados por error de checksum.

### Descarga automática

Project Zomboid descarga los mods automáticamente al arrancar usando su
conexión a Steam (`USE_STEAM=true`).

### Actualizar mods

Los mods se actualizan al arrancar el servidor. Para forzar:

```bash
docker compose restart projectzomboid
```

### Mods del cliente

Los jugadores deben tener los mismos mods suscritos en Steam Workshop.

## Memoria

Ajusta `MEMORY_XMX_GB`, `MEMORY_XMS_GB` y `PZ_MEM_LIMIT` según la RAM del host:

| Host RAM | MEMORY_XMX_GB | MEMORY_XMS_GB | PZ_MEM_LIMIT |
|---|---|---|---|
| 8 GB | 4 | 2 | 5g |
| 12 GB | 6 | 4 | 8g |
| 16 GB | 8 | 6 | 12g |

## Actualizar servidor

Las imágenes de `tailscale/tailscale` y
`indifferentbroccoli/projectzomboid-server-docker` están fijadas por tag y
digest en `docker-compose.yml`. Para actualizar, cambiar de versión o volver a
una versión anterior, sigue la sección
[Mantenimiento](../README.md#mantenimiento) del README.
