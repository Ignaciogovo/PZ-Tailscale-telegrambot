import os
import pathlib
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bot"))

if "httpx" not in sys.modules:
    stub = types.ModuleType("httpx")
    stub.Client = object
    sys.modules["httpx"] = stub

import pz_rcon


class TestValidators(unittest.TestCase):
    def test_username(self):
        self.assertTrue(pz_rcon.validate_username("Player_1-a"))
        self.assertFalse(pz_rcon.validate_username(""))
        self.assertFalse(pz_rcon.validate_username("bad name"))
        self.assertFalse(pz_rcon.validate_username("a" * 33))

    def test_steam_id(self):
        self.assertTrue(pz_rcon.validate_steam_id("76561198000000000"))
        self.assertFalse(pz_rcon.validate_steam_id("7656119800000000"))
        self.assertFalse(pz_rcon.validate_steam_id("7656119800000000x"))

    def test_role(self):
        self.assertTrue(pz_rcon.validate_role("overseer"))
        self.assertFalse(pz_rcon.validate_role("root"))

    def test_parse_players(self):
        output = "Players connected (2):\n- Alice, 76561198000000001\nBob, 76561198000000002\n"
        players = pz_rcon._parse_players(output)
        self.assertEqual(
            players,
            [
                {"name": "Alice", "steam_id": "76561198000000001"},
                {"name": "Bob", "steam_id": "76561198000000002"},
            ],
        )

    def test_rcon_down_raises(self):
        with mock.patch.object(pz_rcon, "rcon_exec", return_value=None):
            with self.assertRaises(ConnectionError):
                pz_rcon.get_players_fast()

    def test_rcon_empty(self):
        with mock.patch.object(pz_rcon, "rcon_exec", return_value="Players connected (0):\n"):
            self.assertEqual(pz_rcon.get_players_fast(), [])


class TestPlayersChecked(unittest.TestCase):
    def test_zero_players(self):
        self.assertEqual(pz_rcon.parse_players_checked("Players connected (0):\n"), [])

    def test_two_players(self):
        output = "Players connected (2):\n- Alice, 76561198000000001\nBob, 76561198000000002\n"
        self.assertEqual(
            pz_rcon.parse_players_checked(output),
            [
                {"name": "Alice", "steam_id": "76561198000000001"},
                {"name": "Bob", "steam_id": "76561198000000002"},
            ],
        )

    def test_invalid_outputs_raise(self):
        for output in (
            "",
            "   ",
            "Connection refused",
            "Players connected (0):\n- Error, algo\n",
            "Players connected (2):\n- Alice, 76561198000000001\n",
            "Players connected (1):\n",
            "Players connected (-1):\n",
            None,
        ):
            with self.assertRaises(ConnectionError, msg=repr(output)):
                pz_rcon.parse_players_checked(output)

    def test_get_players_checked_none_raises(self):
        with mock.patch.object(pz_rcon, "rcon_exec", return_value=None):
            with self.assertRaises(ConnectionError):
                pz_rcon.get_players_checked()

    def test_get_players_checked_uses_strict_parser(self):
        with mock.patch.object(pz_rcon, "rcon_exec", return_value="Players connected (0):\n"):
            self.assertEqual(pz_rcon.get_players_checked(), [])


class TestContainerInfo(unittest.TestCase):
    def _info(self, payload):
        return mock.patch.object(pz_rcon, "_docker_api", return_value=(True, payload))

    def test_info_normalizes_name_and_exit_code(self):
        payload = '{"Name": "/project-zomboid", "State": {"Status": "exited", "ExitCode": 0}}'
        with self._info(payload):
            info = pz_rcon.get_container_info()
        self.assertEqual(info, {
            "ok": True, "name": "project-zomboid", "status": "exited",
            "health": "none", "exit_code": 0,
        })

    def test_info_health(self):
        payload = '{"Name": "/project-zomboid", "State": {"Status": "running", "Health": {"Status": "unhealthy"}}}'
        with self._info(payload):
            info = pz_rcon.get_container_info()
        self.assertEqual(info["health"], "unhealthy")

    def test_info_not_found_and_parse_error(self):
        with mock.patch.object(pz_rcon, "_docker_api", return_value=(False, "404 No such container")):
            self.assertEqual(pz_rcon.get_container_info(), {"ok": False, "error": "not_found"})
        with self._info("not json"):
            self.assertEqual(pz_rcon.get_container_info(), {"ok": False, "error": "parse_error"})

    def test_stop_uses_long_timeout(self):
        with mock.patch.object(pz_rcon, "_docker_api", return_value=(True, "")) as api:
            pz_rcon.stop_container()
        _, kwargs = api.call_args
        self.assertEqual(kwargs["params"]["t"], str(pz_rcon.STOP_TIMEOUT_SECONDS))
        self.assertGreater(kwargs["timeout"], pz_rcon.STOP_TIMEOUT_SECONDS)


class TestServerLogs(unittest.TestCase):
    def test_decode_frames(self):
        raw = b"\x01\x00\x00\x00\x00\x00\x00\x06line1\n\x02\x00\x00\x00\x00\x00\x00\x05err1\n"
        self.assertEqual(pz_rcon._decode_docker_logs(raw), "line1\nerr1\n")

    def test_decode_plain(self):
        self.assertEqual(pz_rcon._decode_docker_logs(b"linea 1\r\nlinea 2\n"), "linea 1\nlinea 2\n")


class TestResolveDbPath(unittest.TestCase):
    def test_finds_server_db(self):
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, "my-server.db")
            open(db, "w").close()
            with mock.patch.dict(os.environ, {"PZ_DB_PATH": os.path.join(d, "missing.db"), "SERVER_NAME": "my-server"}):
                self.assertEqual(pz_rcon.resolve_db_path(), db)

    def test_missing_db_raises(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.dict(os.environ, {"PZ_DB_PATH": os.path.join(d, "missing.db"), "SERVER_NAME": "my-server"}):
                with self.assertRaises(FileNotFoundError):
                    pz_rcon.resolve_db_path()


if __name__ == "__main__":
    unittest.main()
