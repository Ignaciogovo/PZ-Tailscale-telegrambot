"""Tests del proxy Docker (solo stdlib): python3 -m unittest test_proxy -v

No necesitan Docker: docker_request se sustituye por un doble.
"""
import http.client
import threading
import time
import unittest
from unittest.mock import patch

import proxy


class DockerTimeoutTest(unittest.TestCase):
    def test_stop_y_restart_tienen_mas_margen(self):
        # El bot pide stop/restart con t=30 y espera 60 s: el proxy no
        # debe cortar a los 30 s, cuando Docker aún puede estar apagando.
        self.assertEqual(
            proxy.docker_timeout_for("/containers/project-zomboid/stop?t=30"), 55)
        self.assertEqual(
            proxy.docker_timeout_for("/containers/project-zomboid/restart?t=30"), 55)

    def test_resto_usa_timeout_generico(self):
        self.assertEqual(
            proxy.docker_timeout_for("/containers/project-zomboid/json"), 30)
        self.assertEqual(proxy.docker_timeout_for("/_ping"), 30)


class ConcurrenciaTest(unittest.TestCase):
    def test_operacion_lenta_no_bloquea_el_resto(self):
        timeouts = {}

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
            with patch.object(proxy, "docker_request", fake_docker_request):
                resultado_lento = {}

                def peticion_lenta():
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request("POST", "/containers/project-zomboid/stop?t=30")
                    resultado_lento["status"] = conn.getresponse().status
                    conn.close()

                lenta = threading.Thread(target=peticion_lenta)
                lenta.start()
                time.sleep(0.1)  # la lenta ya está en curso

                inicio = time.monotonic()
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request("GET", "/containers/project-zomboid/json")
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
                    timeouts["/containers/project-zomboid/stop?t=30"], 55)
                self.assertEqual(
                    timeouts["/containers/project-zomboid/json"], 30)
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


if __name__ == "__main__":
    unittest.main()
