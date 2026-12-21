import importlib.util
import pathlib
import unittest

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


if __name__ == "__main__":
    unittest.main()
