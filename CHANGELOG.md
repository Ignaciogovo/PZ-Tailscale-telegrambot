# Changelog

Todos los cambios relevantes del proyecto se documentan aquí.

El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/)
y el versionado sigue [Semantic Versioning](https://semver.org/lang/es/).

## [1.0.0] - 2026-12-22

Primera versión pública normalizada.

### Añadido

- Licencia MIT en `LICENSE`.
- Variable `PZ_DATA_ROOT` en `.env` para configurar la ubicación de los
  volúmenes persistentes (por defecto `./data/project-zomboid`).
- Subsección `Mantenimiento → Actualizar el repositorio` en el README.
- Docker Compose arranca por defecto los 4 servicios: `tailscale`,
  `projectzomboid`, `docker-socket-proxy` y `telegram-bot`.
- `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID` son obligatorios al arrancar.
- Versiones de imagen fijadas por tag y digest:
  `tailscale/tailscale:v1.104.7` e
  `indifferentbroccoli/projectzomboid-server-docker:v1.3.1`.
- Documentación de instalación, actualización, backup y desinstalación en el
  README, incluyendo todos los requisitos y variables de `.env`.
- `.gitattributes` para forzar finales de línea LF y
  `proxy/.dockerignore`.

### Cambiado

- Tests consolidados en `tests/`; `pyproject.toml` configura `testpaths`
  únicamente sobre `tests`.
- `pyproject.toml` actualizado a la versión `1.0.0` con metadatos de licencia.
- Documentación de arquitectura, configuración y troubleshooting alineada con
  los servicios de Compose y las imágenes fijadas.

### Eliminado

- `pz-docker/`: copia de referencia del upstream bajo GPL-3.0 que no se usaba
  en Compose. El proyecto pasa a distribuirse íntegramente bajo MIT.
- `docs/PROPUESTA_AUTO_SHUTDOWN_INACTIVIDAD.md`: documento interno de diseño.
- Tests duplicados en `proxy/`.

### Seguridad

- Historial de Git reescrito para eliminar `docs/server.ini` (contenía una
  contraseña RCON antigua), notas personales y la copia GPL-3.0 de `pz-docker/`.

[1.0.0]: https://github.com/Ignaciogovo/PZ-Tailscale-telegrambot/releases/tag/v1.0.0
