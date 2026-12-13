"""Tests de la lista blanca del proxy y de la validación RCON.

Ejecutar: python3 -m unittest proxy.test_proxy_allowlist
(o desde proxy/: python3 -m unittest test_proxy_allowlist)
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import proxy


class TestAllowlist(unittest.TestCase):
    def test_rutas_del_bot_permitidas(self):
        for method, path in [
            ("GET", "/_ping"),
            ("POST", "/rcon"),
            ("GET", "/containers/project-zomboid/json"),
            ("POST", "/containers/project-zomboid/start"),
            ("POST", "/containers/project-zomboid/stop?t=30"),
            ("POST", "/containers/project-zomboid/restart?t=30"),
            ("GET", "/v1.43/containers/project-zomboid/json"),
        ]:
            self.assertTrue(proxy.is_allowed(method, path)[0], f"{method} {path}")

    def test_todo_lo_demas_denegado(self):
        for method, path in [
            ("POST", "/containers/project-zomboid/exec"),
            ("GET", "/containers/project-zomboid/archive?path=/"),
            ("DELETE", "/containers/project-zomboid"),
            ("POST", "/containers/project-zomboid/kill"),
            ("GET", "/containers/json"),
            ("GET", "/containers/otro/json"),
            ("POST", "/containers/create"),
            ("POST", "/build"),
            ("POST", "/images/create"),
            ("POST", "/volumes/create"),
            ("POST", "/networks/create"),
            ("GET", "/info"),
            ("POST", "/exec/abc/start"),
            ("GET", "/rcon"),
            ("DELETE", "/containers/project-zomboid/stop"),
        ]:
            self.assertFalse(proxy.is_allowed(method, path)[0], f"{method} {path}")


class TestRcon(unittest.TestCase):
    def test_comandos_del_bot(self):
        for cmd in ["players", "save", "kickuser pepe", "banid 76561198000000000",
                    "unbanid 76561198000000000", "setaccesslevel pepe admin",
                    "removeuserfromwhitelist pepe"]:
            self.assertTrue(proxy.validate_rcon_command(cmd)[0], cmd)

    def test_rechazados(self):
        for cmd in ["quit", "servermsg hola", "adduser pepe secreto",
                    "kickuser", "kickuser pepe extra", "banid 123",
                    "players extra", "setaccesslevel pepe superadmin", ""]:
            self.assertFalse(proxy.validate_rcon_command(cmd)[0], cmd)


if __name__ == "__main__":
    unittest.main()
