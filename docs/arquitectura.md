# Arquitectura

## Servicios

`docker-compose.yml` levanta 4 servicios:

- **tailscale**: red privada (VPN mesh). Comparte su red con Project Zomboid
  (`network_mode: service:tailscale`), así el servidor de juego no expone
  puertos a Internet.
- **projectzomboid**: servidor dedicado B42. Imagen
  `indifferentbroccoli/projectzomboid-server-docker`. Datos en
  `./data/project-zomboid/`.
- **docker-socket-proxy**: proxy propio (`proxy/`) delante del socket de
  Docker. Solo permite operaciones sobre el contenedor configurado en
  `ALLOWED_CONTAINER` (`PZ_CONTAINER_NAME`).
- **telegram-bot**: bot Python (`bot/`) para administrar el servidor. Habla con
  PZ a través del proxy (RCON) y lee la base de datos SQLite del servidor en
  modo solo lectura.

Red: `pz-internal` (bridge aislado) conecta bot y proxy. Tailscale y PZ
comparten otra red. El bot no tiene acceso directo al socket de Docker.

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
  (`players`, `save`, `quit`, `servermsg`, `kickuser`, `banid`, `unbanid`,
  `adduser`, `setaccesslevel`, `removeuserfromwhitelist`) y valida username,
  Steam ID, rol y contraseña.
- **Bot**: valida usernames, Steam IDs y roles con regex. Solo atiende a
  `TELEGRAM_CHAT_ID` y, si está definido, a `TELEGRAM_ADMIN_IDS`.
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
credenciales, puertos, `SERVER_NAME`, memoria, timezone, hostname de Tailscale
y nombre de contenedor.

## Tests

```bash
python3 -m unittest discover -s tests
```

- `tests/test_proxy.py`: lista blanca del proxy y validación RCON.
- `tests/test_bot.py`: validadores, parseo de jugadores, resolución de la DB y
  detección de RCON caído.
