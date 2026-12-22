import asyncio
import logging
import time
from dataclasses import dataclass

CONFIRM_DELAY_SECONDS = 30
VERIFY_POLL_SECONDS = 2
VERIFY_EXTRA_SECONDS = 30


@dataclass(frozen=True)
class IdleShutdownConfig:
    enabled: bool
    minutes: int
    check_seconds: int


def load_config(environ, logger=None) -> IdleShutdownConfig:
    log = logger or logging.getLogger(__name__)
    disabled = IdleShutdownConfig(False, 0, 0)

    raw_enabled = (environ.get("SERVER_IDLE_SHUTDOWN_ENABLED", "false") or "").strip().lower()
    if raw_enabled == "false":
        return disabled
    if raw_enabled != "true":
        log.warning("SERVER_IDLE_SHUTDOWN_ENABLED inválido (%r); monitor desactivado", raw_enabled)
        return disabled

    raw_minutes = (environ.get("SERVER_IDLE_SHUTDOWN_MINUTES", "30") or "").strip() or "30"
    try:
        minutes = int(raw_minutes)
    except ValueError:
        minutes = 0
    if not 5 <= minutes <= 1440:
        log.error("SERVER_IDLE_SHUTDOWN_MINUTES inválido (%r); monitor desactivado", raw_minutes)
        return disabled

    raw_check = (environ.get("SERVER_IDLE_CHECK_SECONDS", "60") or "").strip() or "60"
    try:
        check_seconds = int(raw_check)
    except ValueError:
        check_seconds = 0
    if not 15 <= check_seconds <= 600:
        log.error("SERVER_IDLE_CHECK_SECONDS inválido (%r); monitor desactivado", raw_check)
        return disabled

    return IdleShutdownConfig(True, minutes, check_seconds)


class IdleShutdown:
    def __init__(
        self,
        config: IdleShutdownConfig,
        container_name: str,
        get_container_info,
        get_players,
        save,
        stop,
        notify=None,
        sleep=asyncio.sleep,
        clock=time.monotonic,
        stop_timeout_seconds: int = 120,
        logger=None,
    ):
        self.config = config
        self.container_name = container_name
        self.get_container_info = get_container_info
        self.get_players = get_players
        self.save = save
        self.stop = stop
        self.notify = notify
        self.sleep = sleep
        self.clock = clock
        self.stop_timeout_seconds = stop_timeout_seconds
        self.logger = logger or logging.getLogger(__name__)
        self._idle_since = None
        self._retry_after = None
        self._last_invalid = None
        self._lock = asyncio.Lock()

    def _invalid(self, reason: str):
        if reason != self._last_invalid:
            self.logger.warning("Sondeo no válido: %s", reason)
            self._last_invalid = reason

    def _valid(self):
        self._last_invalid = None

    def _reset(self, reason: str | None = None):
        if self._idle_since is not None:
            if reason:
                self.logger.info("Periodo de inactividad cancelado: %s", reason)
            self._idle_since = None

    async def _container_info(self):
        try:
            info = await self.get_container_info()
        except Exception as e:
            return None, f"contenedor: {e}"
        if not info or not info.get("ok"):
            return None, f"contenedor: {(info or {}).get('error', 'error')}"
        if info.get("name") != self.container_name:
            return None, f"nombre de contenedor inesperado: {info.get('name')!r}"
        if info.get("status") != "running":
            return None, f"estado: {info.get('status')}"
        if info.get("health") in ("starting", "unhealthy"):
            return None, f"health: {info.get('health')}"
        return info, None

    async def _players_check(self):
        try:
            players = await self.get_players()
        except Exception as e:
            return None, f"RCON: {e}"
        return len(players), None

    async def _empty_probe(self):
        info, reason = await self._container_info()
        if reason:
            self._invalid(reason)
            return False, reason
        count, reason = await self._players_check()
        if reason:
            self._invalid(reason)
            return False, reason
        if count > 0:
            self._valid()
            return False, "jugadores conectados"
        self._valid()
        return True, None

    async def _safe_notify(self, text: str):
        if not self.notify:
            return
        try:
            await self.notify(text)
        except Exception:
            self.logger.warning("No se pudo enviar la notificación de Telegram", exc_info=True)

    def _enter_error_state(self):
        self._idle_since = None
        self._retry_after = self.clock() + self.config.minutes * 60

    async def check_once(self):
        if self._lock.locked():
            return
        async with self._lock:
            await self._check()

    async def _check(self):
        now = self.clock()
        if self._retry_after is not None:
            if now < self._retry_after:
                return
            self._retry_after = None

        empty, reason = await self._empty_probe()
        if not empty:
            self._reset(reason)
            return

        if self._idle_since is None:
            self._idle_since = now
            self.logger.info(
                "Periodo de inactividad iniciado (%d min sin jugadores)", self.config.minutes
            )
            return

        if now - self._idle_since < self.config.minutes * 60:
            return

        await self.sleep(CONFIRM_DELAY_SECONDS)
        empty, reason = await self._empty_probe()
        if not empty:
            self._reset(f"confirmación: {reason}")
            return

        try:
            saved = await self.save()
        except Exception as e:
            saved = False
            self.logger.warning("save falló antes del apagado: %s", e)
        if not saved:
            self.logger.warning("save falló antes del apagado; no se apaga")
            self._reset("save fallido")
            return

        empty, reason = await self._empty_probe()
        if not empty:
            self._reset(f"comprobación previa al stop: {reason}")
            return

        await self._shutdown()

    async def _shutdown(self):
        self.logger.info("Apagado por inactividad iniciado")
        try:
            ok, message = await self.stop()
        except Exception as e:
            ok, message = False, str(e)

        if not ok and message != "Timeout":
            self.logger.error("stop falló: %s", message)
            await self._safe_notify(
                f"❌ Fallo al apagar el servidor por inactividad: {message}. "
                f"No se reintentará hasta pasados {self.config.minutes} minutos."
            )
            self._enter_error_state()
            return

        deadline = self.clock() + self.stop_timeout_seconds + VERIFY_EXTRA_SECONDS
        while True:
            try:
                raw = await self.get_container_info()
            except Exception:
                raw = None
            if raw and raw.get("ok") and raw.get("name") == self.container_name \
                    and raw.get("status") != "running":
                exit_code = raw.get("exit_code")
                self.logger.info("Apagado verificado (ExitCode=%s)", exit_code)
                if exit_code == 137:
                    self.logger.warning("El contenedor terminó con SIGKILL (ExitCode=137)")
                self._idle_since = None
                self._retry_after = None
                await self._safe_notify(
                    f"🛑 Servidor apagado automáticamente por inactividad "
                    f"(código de salida: {exit_code})."
                )
                return
            if self.clock() >= deadline:
                self.logger.error("El contenedor sigue en marcha tras el timeout de apagado")
                await self._safe_notify(
                    f"❌ El servidor no se apagó por inactividad tras el tiempo de espera. "
                    f"No se reintentará hasta pasados {self.config.minutes} minutos."
                )
                self._enter_error_state()
                return
            await self.sleep(VERIFY_POLL_SECONDS)

    async def run(self):
        self.logger.info(
            "Monitor de inactividad activo (%d min, sondeo cada %d s)",
            self.config.minutes, self.config.check_seconds,
        )
        while True:
            try:
                await self.check_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                self.logger.exception("Error inesperado en el monitor de inactividad")
                self._idle_since = None
            await self.sleep(self.config.check_seconds)
