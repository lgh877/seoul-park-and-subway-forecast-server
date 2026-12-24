"""Exercise the Flutter HTTP contract with real model bundles and in-memory PostgREST."""
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import main
from calendar_utils import calendar_rules
from traffic_ui import TrafficSnapshots
from web_api import DIST

ORIGIN = datetime(2026, 12, 24, 20, tzinfo=main.KST)
ROOT = Path(__file__).resolve().parents[1]
ADMIN = "http://localhost:5174"
CALENDAR = "/api/admin/calendars/2027"


def fixture():
    # Shape-only calendar for tests, never write this to an actual database.
    doc = json.loads((ROOT / 'admin_web/test/fixture.json').read_text(encoding="utf-8").replace("2026", "2027"))
    return doc


class MemoryRest:
    def __init__(self):
        self.docs = {}
        self.http = httpx.Client(transport=httpx.MockTransport(self.handle))
        self.database = main.create_client("https://unit.invalid", "test-key",
                                           options=main.ClientOptions(httpx_client=self.http))

    def handle(self, request):
        name = request.url.path.split("/")[-1]
        params = request.url.params
        if name == "annual_calendars":
            if request.method == "POST":
                assert params["on_conflict"] == "year"
                payload = json.loads(request.content)
                self.docs[payload["year"]] = payload
                return httpx.Response(201, json=[payload])
            year = int(params["year"].split(".")[1])
            return httpx.Response(200, json=[self.docs[year]] if year in self.docs else [])
        assert request.method == "GET"
        assert name in {"traffic_yeouido_hourly", "traffic_gangnam_hourly", "weather_hourly"}
        bounds = {key: datetime.fromisoformat(text) for key, text in
                  (x.split(".", 1) for x in params.get_list("ts"))}
        end = bounds["lte"]
        current = bounds.get("gte", end)
        rows = []
        while current <= end:
            row = dict.fromkeys(params["select"].split(","), 420 + current.hour)
            row["ts"] = current.isoformat()
            if name == "weather_hourly":
                row.update(temp_c=4, humidity_pct=65, wind_ms=1, rain_mm=0, snow_cm=0)
            rows.append(row)
            current += timedelta(hours=1)
        return httpx.Response(200, json=rows)


class WebTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.rest = MemoryRest()
        self.addCleanup(self.rest.http.close)
        self.enterContext(patch.dict(os.environ, CALENDAR_SOURCE="supabase", CALENDAR_DIR=tmp.name))
        self.enterContext(patch.object(main, "get_supabase", return_value=self.rest.database))
        self.enterContext(patch.object(main, "get_latest_available_traffic_hour", return_value=ORIGIN))
        self.client = TestClient(main.app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1234))
        self.addCleanup(self.client.close)

    def test_cors_and_local_writes(self):
        for origin, method in [(ADMIN, "PUT"), ("http://127.0.0.1:5174", "PUT"),
                               ("http://localhost:5173", "GET"), ("http://127.0.0.1:5173", "POST")]:
            r = self.client.options(CALENDAR, headers={"Origin": origin,
                "Access-Control-Request-Method": method, "Access-Control-Request-Headers": "content-type"})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.headers["access-control-allow-origin"], origin)
        for origin in ("http://localhost:5173", "https://unknown.invalid"):
            self.assertEqual(self.client.put(CALENDAR, headers={"Origin": origin}, json=fixture()).status_code, 403)
        remote = TestClient(main.app, client=("192.0.2.1", 3456))
        self.assertEqual(remote.put(CALENDAR, json=fixture()).status_code, 403)
        self.assertFalse(self.rest.docs)

    def test_db_calendar_and_all_lines(self):
        endpoint = "/api/predict/yeouido_line5?horizon_hours=48"
        missing = self.client.get(endpoint)
        self.assertEqual(missing.status_code, 503)
        self.assertIn("2027", missing.json()["detail"])
        saved = self.client.put(CALENDAR, json=fixture(), headers={"Origin": ADMIN})
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertTrue(saved.json()["saved"])
        self.assertEqual(self.client.get(CALENDAR).json()["document"], fixture())
        for station in (*main.STATION_GROUPS, "gangnam_line2"):
            r = self.client.get(f"/api/predict/{station}?horizon_hours=48")
            self.assertEqual(r.status_code, 200, r.text)
            result = r.json()
            self.assertEqual(result["station"], station)
            self.assertEqual(len(result["forecasts"]), 48)
            for h, row in enumerate(result["forecasts"], 1):
                self.assertEqual(row["target_ts"], (ORIGIN + timedelta(hours=h)).isoformat())
                self.assertGreaterEqual(row["boarding_pred"], 0)
                self.assertGreaterEqual(row["alighting_pred"], 0)
                if station == "gangnam_line2":
                    self.assertEqual(row["승차인원예측"], row["boarding_pred"])
                    self.assertEqual(row["하차인원예측"], row["alighting_pred"])
                    self.assertEqual(row["예측시각"], row["target_ts"])
        single = self.client.get("/api/predict-single/gangnam_line2?hours_ahead=48").json()
        self.assertEqual(single["forecasts"], result["forecasts"][-1:])

    def test_file_and_rejected_writes(self):
        os.environ["CALENDAR_SOURCE"] = "file"
        self.assertEqual(self.client.get(CALENDAR).status_code, 404)
        self.assertEqual(self.client.put(CALENDAR, json=fixture()).status_code, 200)
        for wrong in ({"reviewed": False}, {"year": 2026}, {"holidays": ["2027-01-01"]},
                      {"schema_version": True}, {"festivals": []}):
            self.assertEqual(self.client.put(CALENDAR, json={**fixture(), **wrong}).status_code, 422)
        self.assertEqual(self.client.get(CALENDAR).json()["document"], fixture())
        self.assertIn("2027-01-01", calendar_rules([2027])[0]["kr_holidays"])
        self.assertFalse(self.rest.docs)

    def test_db_failure_no_false_success(self):
        main.get_supabase.side_effect = RuntimeError("private-error")
        r = self.client.put(CALENDAR, json=fixture())
        self.assertEqual(r.status_code, 503)
        self.assertNotIn("private-error", r.text)
        self.assertFalse(Path(os.environ["CALENDAR_DIR"], "2027.json").exists())

    def test_snapshot_matches_map_and_client_options(self):
        with patch.dict(os.environ, SUPABASE_URL="https://unit.invalid", SUPABASE_KEY="test-key"):
            main.ui_database.cache_clear()
            self.addCleanup(main.ui_database.cache_clear)
            self.assertIsInstance(main.ui_database(), main.Client)
        ui = TrafficSnapshots(main.STATION_CONFIG, main.get_supabase, main.get_latest_available_traffic_hour,
                              clock=lambda: ORIGIN + timedelta(hours=1))
        with patch.object(main.app.state, "traffic_ui", ui, create=True):
            ui.refresh()
            result = self.client.get("/api/traffic/latest").json()
        self.assertEqual(result["status"], "ready")
        features = json.loads((ROOT / "user_web/assets/geo.json").read_text(encoding="utf8"))["features"]
        count = 0
        for group, region in result["regions"].items():
            props = [f["properties"] for f in features if f["properties"]["group"] == group]
            keys = {f"{p['id']}_{d}" for p in props for d in p["directions"]}
            self.assertEqual(keys, set(region["latest_traffic_sample"]))
            self.assertFalse(region["stale"])
            count += len(keys)
        self.assertEqual(count, 15)

    @unittest.skipUnless((DIST / "user/index.html").exists(), "Build web bundles first")
    def test_bundles(self):
        for name in ("user", "admin"):
            self.assertIn(f'<base href="/{name}/">', self.client.get(f"/{name}/").text)
            for path in ("main.dart.js", "flutter_bootstrap.js", "canvaskit/canvaskit.wasm"):
                self.assertEqual(self.client.get(f"/{name}/{path}").status_code, 200)
        for path in ("/.env", "/user/.env", "/models/", "/api/missing"):
            self.assertEqual(self.client.get(path).status_code, 404)
