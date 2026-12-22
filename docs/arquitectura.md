# Arquitectura

## Servicios

`docker-compose.yml` define 4 servicios que se arrancan juntos con
`docker compose up -d`.

- **tailscale**: red privada (VPN mesh). Comparte su red con Project Zomboid
  (`network_mode: service:tailscale`), así el servidor de juego no expone
  puertos a Internet.
- **projectzomboid**: servidor dedicado B42. Imagen
  `indifferentbroccoli/projectzomboid-server-docker` fijada por tag y digest.
  Datos en `PZ_DATA_ROOT` (por defecto `./data/project-zomboid/`).
- **docker-socket-proxy**: proxy propio (`proxy/`) delante del socket de
  Docker. Solo permite operaciones sobre el contenedor configurado en
  `ALLOWED_CONTAINER` (`PZ_CONTAINER_NAME`).
- **telegram-bot**: bot Python (`bot/`) para administrar el servidor. Habla
  con PZ a través del proxy (RCON) y lee la base de datos SQLite del servidor
  en modo solo lectura. Incluye un monitor opcional de inactividad
  (`bot/idle_shutdown.py`) que apaga el servidor de forma ordenada cuando pasa
  el tiempo configurado sin jugadores.

Red: `pz-internal` (bridge aislado) conecta bot y proxy. Tailscale y PZ
comparten la red del contenedor `tailscale` (`network_mode: service:tailscale`).
El bot no tiene acceso directo al socket de Docker.

## Seguridad

- **Proxy de Docker**: lista blanca estricta de método y ruta:
  - `GET /_ping`
  - `POST /rcon`
  - `GET /containers/<PZ_CONTAINER_NAME>/json`
  - `GET /containers/<PZ_CONTAINER_NAME>/logs`
  - `POST /containers/<PZ_CONTAINER_NAME>/start|stop|restart`

  Cualquier otra ruta (volúmenes, imágenes, redes, exec, otros contenedores) se
  rechaza con 403. El proxy necesita root para acceder al socket; el bot corre
  como usuario no-root (`botuser`).
- **RCON**: el proxy valida cada comando contra una lista blanca
  (`players`, `save`, `servermsg`, `kickuser`, `banid`, `unbanid`,
  `setaccesslevel`, `removeuserfromwhitelist`) con número exacto de argumentos
  y valida username, Steam ID y rol. `quit` y `adduser` quedan fuera.
- **Bot**: corre como usuario no-root, sin capacidades (`cap_drop: ALL`) y
  recibe solo las variables de entorno que usa (no el `.env` completo).
  `TELEGRAM_CHAT_ID` y, si está definido, a `TELEGRAM_ADMIN_IDS`.
- **Apagado automático**: solo actúa si el contenedor devuelto por Docker
  coincide con `PZ_CONTAINER`, está `running` y sano, y el parser estricto de
  `players` valida cabecera y número de jugadores. Ante cualquier duda no
  apaga. No usa `kill` (el proxy tampoco lo permite) y guarda con `save` antes
  de `stop`. El proxy comprueba el código de salida real de `rcon-cli` y
  demultiplexa la salida de `exec`.
- **Roles válidos**: `admin`, `moderator`, `overseer`, `user`, `observer`, `gm`.
  El bot no permite kickear a `admin`, `moderator`, `overseer` ni `gm`.

## Flujo de datos

1. El bot pide el estado o ejecuta una acción al proxy (`DOCKER_HOST`).
2. El proxy valida la petición y habla con el socket de Docker:
   - Operaciones de contenedor: API de Docker directamente.
   - RCON: crea un `exec` en el contenedor de PZ con
     `rcon-cli -c /home/steam/server/rcon.yml <comando>`.
3. La lista de usuarios, bans y roles se lee de la DB SQLite montada en
   `/pz-data` (solo lectura).

## Configuración y personalización

Todo lo específico de cada instalación vive en `.env` (ver `.env.example`):
credenciales, puertos, `SERVER_NAME`, memoria, timezone, hostname de Tailscale,
nombre de contenedor, `PZ_DATA_ROOT` y credenciales del bot de Telegram.

## Tests

```bash
python3 -m unittest discover -s tests
```

Opcionalmente, con `pytest` (instalar antes con
`python3 -m pip install pytest`):

```bash
python3 -m pytest
```

- `tests/test_proxy.py`: lista blanca del proxy, validación RCON, salida de
  `exec` (demultiplexado y código de salida), timeouts y concurrencia.
- `tests/test_bot.py`: validadores, parseo de jugadores (incluido el estricto),
  resolución de la DB, estado/información del contenedor y detección de RCON
  caído.
- `tests/test_idle_shutdown.py`: configuración y máquina de estados del
  apagado por inactividad con reloj y dependencias simulados.
