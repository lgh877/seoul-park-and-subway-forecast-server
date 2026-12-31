import asyncio
import unittest
from unittest.mock import patch
import requests
from fastapi import FastAPI
from fastapi.testclient import TestClient
import night_weather as nw


class NightWeather(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        nw._state.update(body=None)
        self.app = FastAPI()
        self.app.include_router(nw.router)

    async def test_periodic_refresh(self):
        body = {"time": "2026-12-31T18:00", "code": 71, "temperature": -1.0}
        stop = asyncio.Event()
        with patch.object(nw, "KEEP", .01), patch.object(nw, "fetch", return_value=body) as f:
            task = asyncio.create_task(nw.refresh_loop(stop))
            try:
                for _ in range(100):
                    if f.call_count >= 2 and nw._state["body"] == body:
                        break
                    await asyncio.sleep(.01)
                self.assertGreaterEqual(f.call_count, 2)
                self.assertEqual(nw._state["body"], body)
            finally:
                stop.set()
                await task

    async def test_endpoint_never_fetches(self):
        with patch.object(nw, "fetch") as f:
            client = TestClient(self.app)
            self.assertEqual(client.get("/api/weather/now").status_code, 503)
            nw._state["body"] = {"time": "2026-12-31T18:00", "code": 71, "temperature": -1.0}
            self.assertEqual(client.get("/api/weather/now").json(), nw._state["body"])
            f.assert_not_called()

    async def test_failure(self):
        stop = asyncio.Event()
        def fail():
            raise requests.Timeout()
        with patch.object(nw, "fetch", side_effect=fail) as f:
            task = asyncio.create_task(nw.refresh_loop(stop))
            try:
                for _ in range(100):
                    if f.called:
                        break
                    await asyncio.sleep(.01)
            finally:
                stop.set()
                await task
            self.assertEqual(f.call_count, 1)
            self.assertIsNone(nw._state["body"])

    async def test_router_lifespan(self):
        with patch.object(nw, "fetch", return_value={"code": 71}) as f:
            async with self.app.router.lifespan_context(self.app):
                for _ in range(100):
                    if nw._state["body"] is not None:
                        break
                    await asyncio.sleep(.01)
                self.assertEqual(nw._state["body"], {"code": 71})
            self.assertEqual(f.call_count, 1)


if __name__ == "__main__":
    unittest.main()
