import asyncio
import logging
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bot"))

from idle_shutdown import IdleShutdown, IdleShutdownConfig, load_config


class FakeClock:
    def __init__(self, on_sleep=None):
        self.now = 0.0
        self.on_sleep = on_sleep

    def __call__(self):
        return self.now

    async def sleep(self, seconds):
        self.now += seconds
        if self.on_sleep:
            self.on_sleep(seconds)
        await asyncio.sleep(0)


class FakeDeps:
    def __init__(self):
        self.container = {
            "ok": True, "name": "project-zomboid", "status": "running",
            "health": "healthy", "exit_code": 0,
        }
        self.players = []
        self.players_calls = 0
        self.save_ok = True
        self.save_error = None
        self.save_calls = 0
        self.stop_result = (True, "Servidor apagado.")
        self.stop_calls = 0
        self.on_stop = None
        self.notifications = []
        self.notify_error = None

    async def container_info(self):
        return dict(self.container)

    async def get_players(self):
        self.players_calls += 1
        return list(self.players)

    async def save(self):
        self.save_calls += 1
        if self.save_error:
            raise self.save_error
        return self.save_ok

    async def stop(self):
        self.stop_calls += 1
        if self.on_stop:
            self.on_stop(self)
        return self.stop_result

    async def notify(self, text):
        if self.notify_error:
            raise self.notify_error
        self.notifications.append(text)


def make_monitor(clock, deps, minutes=5, stop_timeout=120):
    config = IdleShutdownConfig(True, minutes, 60)
    return IdleShutdown(
        config=config,
        container_name="project-zomboid",
        get_container_info=deps.container_info,
        get_players=deps.get_players,
        save=deps.save,
        stop=deps.stop,
        notify=deps.notify,
        sleep=clock.sleep,
        clock=clock,
        stop_timeout_seconds=stop_timeout,
        logger=logging.getLogger("test_idle_shutdown"),
    )


class TestConfig(unittest.TestCase):
    def test_disabled_by_default(self):
        self.assertFalse(load_config({}).enabled)

    def test_enabled_valid(self):
        cfg = load_config({
            "SERVER_IDLE_SHUTDOWN_ENABLED": "TRUE",
            "SERVER_IDLE_SHUTDOWN_MINUTES": "45",
            "SERVER_IDLE_CHECK_SECONDS": "30",
        })
        self.assertTrue(cfg.enabled)
        self.assertEqual((cfg.minutes, cfg.check_seconds), (45, 30))

    def test_invalid_values_disable(self):
        for env in (
            {"SERVER_IDLE_SHUTDOWN_ENABLED": "yes"},
            {"SERVER_IDLE_SHUTDOWN_ENABLED": "true", "SERVER_IDLE_SHUTDOWN_MINUTES": "abc"},
            {"SERVER_IDLE_SHUTDOWN_ENABLED": "true", "SERVER_IDLE_SHUTDOWN_MINUTES": "0"},
            {"SERVER_IDLE_SHUTDOWN_ENABLED": "true", "SERVER_IDLE_SHUTDOWN_MINUTES": "99999"},
            {"SERVER_IDLE_SHUTDOWN_ENABLED": "true", "SERVER_IDLE_CHECK_SECONDS": "10"},
            {"SERVER_IDLE_SHUTDOWN_ENABLED": "true", "SERVER_IDLE_CHECK_SECONDS": "abc"},
        ):
            self.assertFalse(load_config(env).enabled, env)


class TestIdleShutdown(unittest.IsolatedAsyncioTestCase):
    async def test_players_present_never_shuts_down(self):
        clock, deps = FakeClock(), FakeDeps()
        deps.players = ["Alice"]
        m = make_monitor(clock, deps)
        await m.check_once()
        clock.now = 1000
        await m.check_once()
        self.assertEqual(deps.stop_calls, 0)
        self.assertEqual(deps.save_calls, 0)

    async def test_empty_starts_period_and_waits_full_time(self):
        clock, deps = FakeClock(), FakeDeps()
        m = make_monitor(clock, deps)
        await m.check_once()
        clock.now = 299
        await m.check_once()
        self.assertEqual(deps.stop_calls, 0)

    async def test_player_enters_during_wait_resets_period(self):
        clock, deps = FakeClock(), FakeDeps()
        m = make_monitor(clock, deps)
        await m.check_once()
        clock.now = 100
        deps.players = ["Bob"]
        await m.check_once()
        deps.players = []
        clock.now = 400
        await m.check_once()  # nuevo periodo empieza aquí
        clock.now = 699
        await m.check_once()
        self.assertEqual(deps.stop_calls, 0)
        self.assertEqual(deps.save_calls, 0)

    async def test_full_shutdown_flow_notifies_success(self):
        clock, deps = FakeClock(), FakeDeps()
        m = make_monitor(clock, deps)

        def on_stop(d):
            d.container.update(status="exited", exit_code=0)

        deps.on_stop = on_stop
        await m.check_once()
        clock.now = 300
        await m.check_once()
        self.assertEqual(deps.save_calls, 1)
        self.assertEqual(deps.stop_calls, 1)
        self.assertEqual(len(deps.notifications), 1)
        self.assertIn("apagado automáticamente", deps.notifications[0])
        self.assertIn("0", deps.notifications[0])

    async def test_rcon_error_does_not_shut_down(self):
        clock, deps = FakeClock(), FakeDeps()
        m = make_monitor(clock, deps)
        await m.check_once()
        clock.now = 100

        async def broken_players():
            raise ConnectionError("RCON no disponible")

        m.get_players = broken_players
        await m.check_once()
        m.get_players = deps.get_players
        clock.now = 399
        await m.check_once()
        self.assertEqual(deps.stop_calls, 0)

    async def test_invalid_container_states_do_not_count(self):
        for patch in (
            {"status": "starting"},
            {"status": "exited"},
            {"health": "starting"},
            {"health": "unhealthy"},
            {"ok": False, "error": "not_found"},
            {"name": "otro-contenedor"},
        ):
            clock, deps = FakeClock(), FakeDeps()
            deps.container.update(patch)
            m = make_monitor(clock, deps)
            await m.check_once()
            clock.now = 400
            await m.check_once()
            self.assertEqual(deps.stop_calls, 0, patch)

    async def test_container_already_stopped_never_calls_stop(self):
        clock, deps = FakeClock(), FakeDeps()
        deps.container.update(status="exited")
        m = make_monitor(clock, deps)
        for now in (0, 300, 600, 900):
            clock.now = now
            await m.check_once()
        self.assertEqual(deps.stop_calls, 0)
        self.assertEqual(deps.save_calls, 0)

    async def test_save_failure_aborts_without_stop(self):
        clock, deps = FakeClock(), FakeDeps()
        deps.save_ok = False
        m = make_monitor(clock, deps)
        await m.check_once()
        clock.now = 300
        await m.check_once()
        self.assertEqual(deps.save_calls, 1)
        self.assertEqual(deps.stop_calls, 0)
        self.assertEqual(deps.notifications, [])

    async def test_save_exception_aborts_without_stop(self):
        clock, deps = FakeClock(), FakeDeps()
        deps.save_error = ConnectionError("RCON caído")
        m = make_monitor(clock, deps)
        await m.check_once()
        clock.now = 300
        await m.check_once()
        self.assertEqual(deps.stop_calls, 0)

    async def test_stop_error_notifies_once_and_waits_full_period(self):
        clock, deps = FakeClock(), FakeDeps()
        deps.stop_result = (False, "Error: 500")
        m = make_monitor(clock, deps)
        await m.check_once()
        clock.now = 300
        await m.check_once()  # confirmación 30s -> error en t=330
        self.assertEqual(deps.stop_calls, 1)
        self.assertEqual(len(deps.notifications), 1)
        self.assertIn("Fallo", deps.notifications[0])

        clock.now = 629
        await m.check_once()
        self.assertEqual(deps.stop_calls, 1)

        clock.now = 630
        await m.check_once()  # expira la espera, empieza periodo nuevo
        clock.now = 930
        deps.stop_result = (True, "Servidor apagado.")
        deps.on_stop = lambda d: d.container.update(status="exited", exit_code=0)
        await m.check_once()
        self.assertEqual(deps.stop_calls, 2)

    async def test_stop_timeout_continues_to_verification(self):
        clock, deps = FakeClock(), FakeDeps()
        deps.stop_result = (False, "Timeout")
        deps.on_stop = lambda d: d.container.update(status="exited", exit_code=0)
        m = make_monitor(clock, deps)
        await m.check_once()
        clock.now = 300
        await m.check_once()
        self.assertEqual(deps.stop_calls, 1)
        self.assertEqual(len(deps.notifications), 1)
        self.assertIn("apagado automáticamente", deps.notifications[0])

    async def test_verify_timeout_errors_without_retry(self):
        clock, deps = FakeClock(), FakeDeps()
        m = make_monitor(clock, deps, stop_timeout=10)
        await m.check_once()
        clock.now = 300
        await m.check_once()
        self.assertEqual(deps.stop_calls, 1)
        self.assertEqual(len(deps.notifications), 1)
        self.assertIn("no se apagó", deps.notifications[0])
        # no reintenta hasta pasado un periodo completo
        clock.now = 300 + 30 + 10 + 30 + 299
        await m.check_once()
        self.assertEqual(deps.stop_calls, 1)

    async def test_sigkill_exit_code_is_reported(self):
        clock, deps = FakeClock(), FakeDeps()
        deps.on_stop = lambda d: d.container.update(status="exited", exit_code=137)
        m = make_monitor(clock, deps)
        await m.check_once()
        clock.now = 300
        await m.check_once()
        self.assertIn("137", deps.notifications[0])

    async def test_player_joins_during_confirmation_cancels(self):
        clock = FakeClock()
        deps = FakeDeps()
        m = make_monitor(clock, deps)

        def on_sleep(seconds):
            if seconds == 30:
                deps.players = ["Bob"]

        clock.on_sleep = on_sleep
        await m.check_once()
        clock.now = 300
        await m.check_once()
        self.assertEqual(deps.save_calls, 0)
        self.assertEqual(deps.stop_calls, 0)

    async def test_player_joins_before_stop_cancels(self):
        clock, deps = FakeClock(), FakeDeps()
        m = make_monitor(clock, deps)

        async def players_third_check():
            deps.players_calls += 1
            return ["Bob"] if deps.players_calls >= 4 else []

        m.get_players = players_third_check
        await m.check_once()
        clock.now = 300
        await m.check_once()
        self.assertEqual(deps.save_calls, 1)
        self.assertEqual(deps.stop_calls, 0)

    async def test_two_simultaneous_triggers_only_one_stop(self):
        clock, deps = FakeClock(), FakeDeps()
        deps.on_stop = lambda d: d.container.update(status="exited", exit_code=0)
        m = make_monitor(clock, deps)
        await m.check_once()
        clock.now = 300
        await asyncio.gather(m.check_once(), m.check_once())
        self.assertEqual(deps.stop_calls, 1)
        self.assertEqual(deps.save_calls, 1)

    async def test_notify_failure_does_not_break_shutdown(self):
        clock, deps = FakeClock(), FakeDeps()
        deps.notify_error = RuntimeError("Telegram caído")
        deps.on_stop = lambda d: d.container.update(status="exited", exit_code=0)
        m = make_monitor(clock, deps)
        await m.check_once()
        clock.now = 300
        await m.check_once()
        self.assertEqual(deps.stop_calls, 1)

    async def test_run_survives_unexpected_exception(self):
        clock, deps = FakeClock(), FakeDeps()

        class BrokenClock(FakeClock):
            def __call__(self):
                self.calls = getattr(self, "calls", 0) + 1
                if self.calls == 1:
                    raise RuntimeError("boom")
                return self.now

        c = BrokenClock()
        m = make_monitor(c, deps)
        sleeps = []

        async def fake_sleep(seconds):
            sleeps.append(seconds)
            if len(sleeps) >= 2:
                raise asyncio.CancelledError()
            await asyncio.sleep(0)

        m.sleep = fake_sleep
        with self.assertRaises(asyncio.CancelledError):
            await m.run()
        self.assertGreaterEqual(len(sleeps), 2)


if __name__ == "__main__":
    unittest.main()
