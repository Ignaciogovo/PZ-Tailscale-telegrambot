# Troubleshooting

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

## Bot no responde o responde "No autorizado"

- Comprobar `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID` en `.env`.
- Si defines `TELEGRAM_ADMIN_IDS`, tu ID de usuario debe estar en la lista.
- Ver logs: `docker compose logs -f telegram-bot`.
- Si el bot dice que el contenedor no existe, comprobar `PZ_CONTAINER_NAME`.
