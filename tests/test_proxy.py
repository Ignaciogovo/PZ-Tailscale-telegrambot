import importlib.util
import json
import pathlib
import unittest
from unittest import mock

PROXY_PATH = pathlib.Path(__file__).resolve().parents[1] / "proxy" / "proxy.py"
spec = importlib.util.spec_from_file_location("pz_proxy", PROXY_PATH)
proxy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(proxy)


class TestProxyWhitelist(unittest.TestCase):
    def test_allowed_routes(self):
        name = proxy.ALLOWED_CONTAINER
        cases = [
            ("GET", "/_ping"),
            ("POST", "/rcon"),
            ("GET", f"/containers/{name}/json"),
            ("GET", f"/containers/{name}/logs"),
            ("GET", f"/containers/{name}/logs?stdout=1&stderr=1&tail=30"),
            ("POST", f"/containers/{name}/start"),
            ("POST", f"/containers/{name}/stop"),
            ("POST", f"/containers/{name}/stop?t=30"),
            ("POST", f"/containers/{name}/restart"),
        ]
        for method, path in cases:
            ok, reason = proxy.is_allowed(method, path)
            self.assertTrue(ok, f"{method} {path}: {reason}")

    def test_denied_routes(self):
        name = proxy.ALLOWED_CONTAINER
        cases = [
            ("GET", "/info"),
            ("GET", "/volumes"),
            ("GET", "/images/json"),
            ("GET", "/containers/json"),
            ("GET", "/containers/other/json"),
            ("POST", "/images/create"),
            ("POST", f"/containers/{name}/exec"),
            ("POST", f"/containers/{name}/logs"),
            ("GET", "/containers/other/logs"),
            ("POST", "/exec/abc/start"),
            ("DELETE", f"/containers/{name}"),
            ("PUT", f"/containers/{name}/json"),
            ("GET", "/rcon"),
            ("POST", "/_ping"),
        ]
        for method, path in cases:
            ok, _ = proxy.is_allowed(method, path)
            self.assertFalse(ok, f"{method} {path} debería estar bloqueado")

    def test_validate_rcon_command(self):
        self.assertTrue(proxy.validate_rcon_command("players")[0])
        self.assertTrue(proxy.validate_rcon_command("setaccesslevel alice overseer")[0])
        self.assertFalse(proxy.validate_rcon_command("quit; rm -rf /")[0])
        self.assertFalse(proxy.validate_rcon_command("setaccesslevel alice root")[0])
        self.assertFalse(proxy.validate_rcon_command("kickuser")[0])


class TestExecOutput(unittest.TestCase):
    def test_decode_frames(self):
        raw = b"\x01\x00\x00\x00\x00\x00\x00\x17Players connected (0):\n"
        self.assertEqual(proxy.decode_exec_output(raw), "Players connected (0):\n")

    def test_decode_plain_fallback(self):
        self.assertEqual(proxy.decode_exec_output(b"linea 1\r\nlinea 2\n"), "linea 1\nlinea 2\n")

    def test_decode_preserves_multibyte_frames(self):
        text = "Players connected (1):\n- José, 76561198000000001\n"
        data = text.encode()
        raw = b"\x01\x00\x00\x00" + len(data).to_bytes(4, "big") + data
        self.assertEqual(proxy.decode_exec_output(raw), text)

    def test_exec_rcon_returns_demuxed_output_on_success(self):
        framed = b"\x01\x00\x00\x00\x00\x00\x00\x17Players connected (0):\n"
        responses = [
            (201, json.dumps({"Id": "abc"})),
            (200, framed),
            (200, json.dumps({"ExitCode": 0})),
        ]
        with mock.patch.object(proxy, "docker_request", side_effect=responses) as req:
            ok, output = proxy.docker_exec_rcon("players")
        self.assertTrue(ok)
        self.assertEqual(output, "Players connected (0):")
        start_call = req.call_args_list[1]
        self.assertTrue(start_call.kwargs.get("raw"))

    def test_exec_rcon_nonzero_exit_fails(self):
        responses = [
            (201, json.dumps({"Id": "abc"})),
            (200, b"\x02\x00\x00\x00\x00\x00\x00\x05error"),
            (200, json.dumps({"ExitCode": 1})),
        ]
        with mock.patch.object(proxy, "docker_request", side_effect=responses):
            ok, output = proxy.docker_exec_rcon("save")
        self.assertFalse(ok)
        self.assertIn("exit 1", output)

    def test_exec_rcon_inspect_failure_is_fail_closed(self):
        responses = [
            (201, json.dumps({"Id": "abc"})),
            (200, b"ok"),
            (500, "error"),
        ]
        with mock.patch.object(proxy, "docker_request", side_effect=responses):
            ok, _ = proxy.docker_exec_rcon("players")
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
