import http.client
import importlib.util
import json
import pathlib
import threading
import time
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
            ("GET", "/v1.43/containers/project-zomboid/json"),
            ("GET", f"/containers/{name}/logs"),
            ("GET", f"/containers/{name}/logs?stdout=1&stderr=1&tail=30"),
            ("POST", f"/containers/{name}/start"),
            ("POST", f"/containers/{name}/stop"),
            ("POST", f"/containers/{name}/stop?t=30"),
            ("POST", f"/containers/{name}/restart"),
            ("POST", f"/containers/{name}/restart?t=30"),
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
            ("POST", "/build"),
            ("POST", "/containers/create"),
            ("POST", "/volumes/create"),
            ("POST", "/networks/create"),
            ("POST", f"/containers/{name}/exec"),
            ("POST", f"/containers/{name}/logs"),
            ("GET", "/containers/other/logs"),
            ("POST", f"/containers/{name}/kill"),
            ("GET", f"/containers/{name}/archive?path=/"),
            ("POST", "/exec/abc/start"),
            ("GET", "/rcon"),
            ("POST", "/_ping"),
            ("DELETE", f"/containers/{name}"),
            ("DELETE", f"/containers/{name}/stop"),
            ("PUT", f"/containers/{name}/json"),
        ]
        for method, path in cases:
            ok, _ = proxy.is_allowed(method, path)
            self.assertFalse(ok, f"{method} {path} debería estar bloqueado")

    def test_validate_rcon_command(self):
        for cmd in [
            "players",
            "save",
            "servermsg hola",
            "kickuser pepe",
            "banid 76561198000000000",
            "unbanid 76561198000000000",
            "setaccesslevel pepe admin",
            "setaccesslevel pepe overseer",
            "removeuserfromwhitelist pepe",
        ]:
            self.assertTrue(proxy.validate_rcon_command(cmd)[0], cmd)
        for cmd in [
            "quit; rm -rf /",
            "adduser pepe secreto",
            "servermsg",
            "kickuser",
            "kickuser pepe extra",
            "banid 123",
            "players extra",
            "setaccesslevel pepe root",
            "setaccesslevel pepe superadmin",
            "",
        ]:
            self.assertFalse(proxy.validate_rcon_command(cmd)[0], cmd)


class TestProxyTimeouts(unittest.TestCase):
    def test_stop_y_restart_tienen_mas_margen(self):
        name = proxy.ALLOWED_CONTAINER
        # El bot pide stop/restart con t=30 y espera 60 s: el proxy no
        # debe cortar a los 30 s, cuando Docker aún puede estar apagando.
        self.assertEqual(
            proxy.docker_timeout_for(f"/containers/{name}/stop?t=30"), 55)
        self.assertEqual(
            proxy.docker_timeout_for(f"/containers/{name}/restart?t=30"), 55)
        self.assertEqual(
            proxy.docker_timeout_for(f"/containers/{name}/stop?t=120"), 145)

    def test_resto_usa_timeout_generico(self):
        name = proxy.ALLOWED_CONTAINER
        self.assertEqual(
            proxy.docker_timeout_for(f"/containers/{name}/json"), 30)
        self.assertEqual(proxy.docker_timeout_for("/_ping"), 30)


class TestProxyConcurrency(unittest.TestCase):
    def test_operacion_lenta_no_bloquea_el_resto(self):
        timeouts = {}
        name = proxy.ALLOWED_CONTAINER

        def fake_docker_request(method, path, body=None, timeout=30):
            timeouts[path] = timeout
            if path.endswith("/stop?t=30"):
                time.sleep(1.0)  # apagado lento
                return 204, ""
            return 200, "{}"

        server = proxy.make_server(0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with mock.patch.object(proxy, "docker_request", fake_docker_request):
                resultado_lento = {}

                def peticion_lenta():
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request("POST", f"/containers/{name}/stop?t=30")
                    resp = conn.getresponse()
                    resp.read()
                    resultado_lento["status"] = resp.status
                    conn.close()

                lenta = threading.Thread(target=peticion_lenta)
                lenta.start()
                time.sleep(0.1)  # la lenta ya está en curso

                inicio = time.monotonic()
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request("GET", f"/containers/{name}/json")
                respuesta = conn.getresponse()
                respuesta.read()
                conn.close()
                duracion = time.monotonic() - inicio

                self.assertEqual(respuesta.status, 200)
                # Con el servidor monohilo anterior esto tardaba ~0,9 s
                # (esperaba a que terminara el stop).
                self.assertLess(duracion, 0.5)
                self.assertTrue(lenta.is_alive())

                lenta.join(timeout=5)
                self.assertEqual(resultado_lento["status"], 204)
                self.assertEqual(
                    timeouts[f"/containers/{name}/stop?t=30"], 55)
                self.assertEqual(
                    timeouts[f"/containers/{name}/json"], 30)
        finally:
            server.shutdown()
            server.server_close()

    def test_contenedor_no_permitido_sigue_bloqueado(self):
        server = proxy.make_server(0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/containers/otro-contenedor/json")
            respuesta = conn.getresponse()
            respuesta.read()
            conn.close()
            self.assertEqual(respuesta.status, 403)
        finally:
            server.shutdown()
            server.server_close()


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
