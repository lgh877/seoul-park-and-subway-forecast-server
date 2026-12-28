import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from web_api import install_web
from web_bundle_check import check_bundle, UnsafeBundle


class MapsRuntimeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ("user", "admin"):
            directory = self.root / name
            directory.mkdir()
            (directory / "index.html").write_text(name)
        self.bundle = self.root / "user/main.dart.js"
        self.bundle.write_text("clean")

    def client(self):
        app = FastAPI()
        install_web(app, lambda: self.fail("unexpected DB access"), self.root)
        return TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 4321))

    def test_public_config(self):
        with patch.dict(os.environ, {"GOOGLE_MAPS_BROWSER_KEY": " public ",
                                     "SUPABASE_KEY": "private", "SEOUL_API_KEY": "private"}):
            r = self.client().get("/api/config/maps", headers={"Origin": "http://localhost:5173"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"browserKey": "public"})
        self.assertEqual(r.headers["cache-control"], "no-store")
        self.assertEqual(r.headers["access-control-allow-origin"], "http://localhost:5173")

    def test_legacy_key_is_never_returned(self):
        with patch.dict(os.environ, {"GOOGLE_MAPS_API_KEY": "legacy"}, clear=True):
            self.assertEqual(self.client().get("/api/config/maps").json(), {"browserKey": None})

    def test_clean_bundle(self):
        self.assertEqual(self.client().get("/user/").text, "user")

    def test_exposed_bundle_isolated(self):
        key = "AIza" + "x" * 35
        self.bundle.write_text(key)
        with self.assertLogs("web_api", "ERROR") as logs:
            client = self.client()
        self.assertNotIn(key, str(logs.output))
        self.assertEqual(client.get("/user/").status_code, 503)
        self.assertEqual(client.get("/user/main.dart.js").status_code, 503)
        self.assertEqual(client.get("/admin/").text, "admin")
        self.assertEqual(client.get("/api/config/maps").status_code, 200)

    def test_env_asset(self):
        (self.bundle.parent / ".env").touch()
        with self.assertRaises(UnsafeBundle):
            check_bundle(self.bundle.parent)
