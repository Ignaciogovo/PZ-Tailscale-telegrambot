# Troubleshooting

> Las rutas de datos de este documento usan el valor por defecto
> `./data/project-zomboid`. Si has definido otro `PZ_DATA_ROOT` en `.env`,
> sustituye esa ruta por el tuyo. Los scripts de `scripts/` lo leen
> automáticamente.

## Servidor no arranca

```bash
docker compose logs projectzomboid | tail -50
```

Causas comunes:
- Puerto en uso: `sudo lsof -i :16261`
- Memoria insuficiente: reducir `MEMORY_XMX_GB`
- Permisos: `sudo chown -R 1000:1000 ./data/project-zomboid`

## No puedo conectar desde el cliente

1. Verificar servidor corriendo: `docker compose ps`
2. Verificar logs: `docker compose logs projectzomboid`
3. Esperar inicialización: `LuaNet: Initialization [DONE]`
4. Verificar Tailscale: `docker compose exec tailscale tailscale status`
5. **Verificar versiones**: cliente y servidor deben tener la misma versión de PZ
6. Diagnóstico completo: `./scripts/diagnostico-vpn.sh`

### Verificar versión del servidor

```bash
docker compose logs projectzomboid | grep -i "build\|version\|42\." | head -10
```

### Verificar versión del cliente

En Project Zomboid: menú principal → abajo a la derecha.

Ambas deben ser **exactamente iguales**.

### Síntomas de incompatibilidad de versión

- Error "nombre de usuario desconocido"
- Warning: `No packet handler for type: ...`
- El cliente se conecta pero es desconectado inmediatamente

## Error "La versión de la workshop es diferente a la del servidor"

Un mod del Workshop se actualizó mientras el servidor estaba en marcha. El
servidor mantiene la versión antigua cacheada.

**Solución**: reiniciar el servidor para que descargue la nueva versión:

```bash
docker compose restart projectzomboid
```

## Mods no se descargan

```bash
# Verificar USE_STEAM=true en .env
grep "USE_STEAM" .env

# Ver logs de descarga
docker compose logs projectzomboid | grep -i "workshop\|download"

# Reiniciar
docker compose restart projectzomboid
```

## Mods no se cargan

```bash
# Verificar server.ini (SERVER_NAME es el valor de .env)
cat "./data/project-zomboid/server-data/Server/<SERVER_NAME>.ini" | grep -E "Mods|WorkshopItems"

# Verificar orden (dependencias primero)
# Reiniciar
docker compose restart projectzomboid
```

## Clientes expulsados con error de checksum

```bash
# Verificar DoLuaChecksum=false
grep "DoLuaChecksum" "./data/project-zomboid/server-data/Server/<SERVER_NAME>.ini"

# Si no está o está en true, cambiar a false y reiniciar
docker compose restart projectzomboid
```

## Tailscale no conecta

```bash
docker compose logs tailscale
docker compose exec tailscale tailscale status
```

Si es necesario re-autenticar:

```bash
docker compose down
sudo rm -rf ./data/project-zomboid/tailscale
docker compose up -d
# Seguir el enlace de autenticación en los logs
```

## Error de permisos

```bash
sudo chown -R 1000:1000 ./data/project-zomboid
```

Ajusta `1000:1000` a los valores de `PUID`/`PGID` en `.env`.

## Servidor consume mucha RAM

La JVM usa ~20-30% más que `MEMORY_XMX_GB` (metaspace, JIT, buffers).

- Reducir `MEMORY_XMX_GB` en `.env`
- Ajustar `PZ_MEM_LIMIT` en `.env`

## El servidor se apagó solo

Comprueba si el apagado automático por inactividad está activo:

```bash
grep "SERVER_IDLE" .env
docker compose logs telegram-bot | grep -i "inactividad"
```

El bot registra `Apagado por inactividad iniciado` y `Apagado verificado`
cuando apaga por esta vía. El `ExitCode` normal en esta imagen es 143 (SIGTERM
atendido por `init.sh`); 137 significa que Docker tuvo que matar el proceso.
Si no quieres este comportamiento, pon
`SERVER_IDLE_SHUTDOWN_ENABLED=false` y recrea el bot
(`docker compose up -d telegram-bot`).

## El servidor no se apaga por inactividad

- Confirma `SERVER_IDLE_SHUTDOWN_ENABLED=true` en `.env` y que el bot se
  recreó después (`docker compose up -d telegram-bot`).
- Revisa los logs del bot: si aparece `Sondeo no válido` o `save falló`, el
  monitor no apagará hasta que el problema se resuelva.
- Si hay jugadores conectados o el contenedor está `starting`/`unhealthy`, el
  contador se reinicia. Tras un fallo de apagado espera un periodo completo.
- Un reinicio del bot reinicia la cuenta desde cero.

## RCON caído

Si RCON no responde, el bot lo indica en el menú de jugadores y el monitor de
inactividad **no apaga** el servidor. Comprueba que el contenedor está
arrancado y sano:

```bash
docker compose ps
docker compose logs docker-socket-proxy | tail -30
```

El proxy devuelve error si `rcon-cli` termina con código distinto de 0.

## Bot no responde o responde "No autorizado"

- Comprobar `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID` en `.env`.
- Si defines `TELEGRAM_ADMIN_IDS`, tu ID de usuario debe estar en la lista.
- Ver logs: `docker compose logs -f telegram-bot`.
- Si el bot dice que el contenedor no existe, comprobar `PZ_CONTAINER_NAME`.
