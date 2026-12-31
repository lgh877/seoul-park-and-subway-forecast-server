"""Current weather for the UI only; never updates model inputs."""
import asyncio
import logging
import math
from contextlib import asynccontextmanager

import requests
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

log = logging.getLogger(__name__)
KEEP = 300
_state = {"body": None}


def amount(now, key):
    value = now.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) and value >= 0 else None


def fetch():
    r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=6, params={
        "latitude": 37.5285, "longitude": 126.9328, "timezone": "Asia/Seoul",
        "current": "temperature_2m,weather_code,snowfall,rain,precipitation"})
    r.raise_for_status()
    now = r.json()["current"]
    raw_code = int(now["weather_code"])
    snowfall = amount(now, "snowfall")
    rain = amount(now, "rain")
    precipitation = amount(now, "precipitation")
    code = raw_code
    snow_codes = (71, 73, 75, 77, 85, 86)
    rain_codes = (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99)
    if snowfall is not None and snowfall > 0:
        if code not in snow_codes:
            code = 71
    elif code not in snow_codes and rain is not None and rain > 0:
        if code not in rain_codes:
            code = 61
    return {"time": str(now["time"]), "code": code, "raw_code": raw_code,
            "temperature": float(now["temperature_2m"]),
            "snowfall_cm": snowfall, "rain_mm": rain,
            "precipitation_mm": precipitation}


async def refresh_loop(stop):
    while not stop.is_set():
        try:
            _state["body"] = await asyncio.to_thread(fetch)
        except (requests.RequestException, KeyError, TypeError, ValueError) as exc:
            _state["body"] = None
            log.warning("Current weather refresh failed: %s", type(exc).__name__)
        try:
            await asyncio.wait_for(stop.wait(), timeout=KEEP)
        except asyncio.TimeoutError:
            pass


@asynccontextmanager
async def lifespan(app):
    _state["body"] = None
    stop = asyncio.Event()
    task = asyncio.create_task(refresh_loop(stop))
    try:
        yield
    finally:
        stop.set()
        await task


router = APIRouter(lifespan=lifespan)


@router.get("/api/weather/now")
def weather_now():
    body = _state["body"]
    if body is None:
        raise HTTPException(503, "현재 날씨를 받지 못했습니다.")
    return JSONResponse(body, headers={"Cache-Control": "no-store"})
