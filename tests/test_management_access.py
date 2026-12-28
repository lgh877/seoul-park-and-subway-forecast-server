import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import FastAPI
from fastapi.testclient import TestClient
from web_api import install_web


class ManagementAccess(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for name in ("user", "admin"):
            (root / name).mkdir()
            (root / name / "index.html").write_text(name)
        self.app = FastAPI()
        install_web(self.app, lambda: None, root)
        self.local = self.connect("127.0.0.1")

    def connect(self, peer):
        client = TestClient(self.app, base_url="http://127.0.0.1:8000",
                            client=(peer, 1234), follow_redirects=False)
        self.addCleanup(client.close)
        return client

    def test_direct(self):
        for path in ("/admin/", "/docs", "/redoc", "/openapi.json"):
            r = self.local.get(path)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.headers["cache-control"], "no-store")

    def test_remote_and_tunnel(self):
        remote = self.connect("192.0.2.8")
        for client, headers in [(remote, {}), (self.local, {"Host": "demo.trycloudflare.com"}),
                                (self.local, {"CF-Ray": "example"}),
                                (self.local, {"X-Forwarded-For": "127.0.0.1"}),
                                (self.local, {"Origin": "https://other.invalid"})]:
            for path in ("/admin", "/admin/", "/admin/main.dart.js", "/docs",
                         "/docs/oauth2-redirect", "/redoc", "/openapi.json",
                         "/api/admin/calendars/2027"):
                self.assertEqual(client.get(path, headers=headers).status_code, 403, path)
            self.assertEqual(client.put("/api/admin/calendars/2027", json={},
                                        headers=headers).status_code, 403)
            for path in ("/user/", "/api/config/maps"):
                self.assertEqual(client.get(path, headers=headers).status_code, 200)
