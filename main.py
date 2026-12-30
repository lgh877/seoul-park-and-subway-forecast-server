import logging
import os
import threading
import time
import xml.etree.ElementTree as ET
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from functools import cache
from pathlib import Path
from typing import Annotated, Dict, List, Optional, Set, Tuple
from zoneinfo import ZoneInfo

import joblib
import numpy as np
import pandas as pd
import requests
from apscheduler.schedulers.background import BackgroundScheduler
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Path as PathParam, Query
from fastapi.responses import JSONResponse
from web_api import install_web
import parking3
import parking1
import asyncio
from traffic_ui import TrafficSnapshots
from supabase import Client, ClientOptions, create_client

from model_inference import (
    STATION_GROUPS,
    ForecastInputs,
    load_forecast_model,
    load_forecast_spec,
    predict_forecast,
    prepare_traffic,
    prepare_weather,
    traffic_history_hours,
    weather_window,
)

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("SubwayDataBackend")

BASE_DIR = Path(__file__).resolve().parent
KST = ZoneInfo("Asia/Seoul")

LOOKBACK_TRAFFIC_HOURS = 504
PAST_WEATHER_HOURS = 54
FUTURE_WEATHER_HOURS = 72
MIN_API_INTERVAL_SEC = 0.2
WEATHER_DB_COLUMNS = {
    "temp_c": "기온(°C)",
    "rain_mm": "강수량(mm)",
    "humidity_pct": "습도(%)",
    "wind_ms": "풍속(m/s)",
}

EVENT_EXCLUSION_NOTICE = (
    "[안내] 규모 예측이 불가능한 비정형 대형 행사(집회·마라톤 등)는 "
    "모델링 범위에서 제외되어 실제 혼잡도와 차이가 발생할 수 있습니다."
)

STATION_CONFIG = {
    "yeouido": {
        "label": "여의도 [5·9호선]",
        "input_model": "yeouido_line5",
        "lat": 37.5216,
        "lon": 126.9242,
        "traffic_table": "traffic_yeouido_hourly",
        "spots": ["C-06", "C-07", "C-08", "D-28", "D-41"],
        "db_to_model_col": {
            "c06_in": "C-06_유입",
            "c07_in": "C-07_유입",
            "c08_in": "C-08_유입",
            "d28_in": "D-28_유입",
            "d41_in": "D-41_유입",
            "c06_out": "C-06_유출",
            "c08_out": "C-08_유출",
            "d28_out": "D-28_유출",
            "d41_out": "D-41_유출",
        },
        "imputer_path": BASE_DIR / "models" / "traffic_fallback_imputer.joblib",
    },
    "gangnam": {
        "label": "강남 [2호선·신분당선]",
        "input_model": "gangnam_shinbundang",
        "lat": 37.4979,
        "lon": 127.0276,
        "traffic_table": "traffic_gangnam_hourly",
        "spots": ["D-35", "D-37", "D-43"],
        "db_to_model_col": {
            "d35_in": "D-35_유입",
            "d37_in": "D-37_유입",
            "d43_in": "D-43_유입",
            "d35_out": "D-35_유출",
            "d37_out": "D-37_유출",
            "d43_out": "D-43_유출",
        },
        "imputer_path": BASE_DIR / "models" / "gangnam_traffic_fallback_imputer.joblib",
    },
}

SYNC_LOCKS = {k: threading.Lock() for k in STATION_CONFIG}
SYNC_STATE = {
    k: {
        "status": "loading",
        "progress_pct": 0.0,
        "done_hours": 0,
        "total_hours": traffic_history_hours(load_forecast_spec(cfg["input_model"])) + 1,
        "message": "로딩중: 과거 교통량 데이터 확인 중...",
        "latest_traffic_ts": None,
    }
    for k, cfg in STATION_CONFIG.items()
}


class ForecastDataUnavailable(RuntimeError):
    pass


@cache
def get_supabase() -> Client:
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")
    if not url or not key:
        raise ForecastDataUnavailable("SUPABASE_URL과 SUPABASE_KEY를 설정해야 합니다.")
    return create_client(url, key)


def now_kst() -> datetime:
    return datetime.now(KST)


def get_latest_available_traffic_hour(now: Optional[datetime] = None) -> datetime:
    """분을 버림한 기준에서 1시간 전 시각 반환 (예: 16:30 -> 15:00+09:00)"""
    now = now or now_kst()
    now = now.replace(tzinfo=KST) if now.tzinfo is None else now.astimezone(KST)
    return now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)


def to_kst_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=KST)
    else:
        dt = dt.astimezone(KST)
    return dt.isoformat()


def _classify_day_type(ts: pd.Timestamp, kr_holidays: Set[str], kr_myeongjeol: Set[str]) -> str:
    ymd = ts.strftime("%Y-%m-%d")
    if ymd in kr_myeongjeol:
        return "명절"
    if ts.dayofweek >= 5 or ymd in kr_holidays:
        return "주말"
    return "평일"


class FallbackImputerWrapper:
    def __init__(self, path: Path):
        self.available = False
        if not path.is_file():
            logger.warning(f"결측 보정 파일이 없어 HGBR 자체 NaN 분기만 사용합니다: {path}")
            return
        obj = joblib.load(path)
        self.kr_holidays = set(obj["kr_holidays"])
        self.kr_myeongjeol = set(obj["kr_myeongjeol"])
        self.lookup_m_d_h = obj["lookup_m_d_h"]
        self.lookup_d_h = obj["lookup_d_h"]
        self.lookup_h = obj["lookup_h"]
        self.global_median = obj["global_median"]
        self.available = True

    def get_value(self, ts: pd.Timestamp, col: str) -> float:
        if not self.available:
            return np.nan
        m, h = ts.month, ts.hour
        from calendar_utils import calendar_rules
        rules, _ = calendar_rules([ts.year], {"kr_holidays": self.kr_holidays, "kr_myeongjeol": self.kr_myeongjeol})
        d_type = _classify_day_type(ts, rules["kr_holidays"], rules["kr_myeongjeol"])
        for table, key in [
            (self.lookup_m_d_h, (m, d_type, h)),
            (self.lookup_d_h, (d_type, h)),
            (self.lookup_h, h),
        ]:
            val = table.get(key, {}).get(col, np.nan)
            if pd.notna(val):
                return float(val)
        return float(self.global_median.get(col, np.nan))


IMPUTERS: Dict[str, FallbackImputerWrapper] = {}


def update_sync_status(
    station_group: str,
    status: str,
    done_hours: int,
    total_hours: int,
    message: str,
    latest_ts: Optional[datetime] = None,
) -> None:
    pct = round((done_hours / max(total_hours, 1)) * 100.0, 1)
    latest_iso = to_kst_iso(latest_ts) if latest_ts else SYNC_STATE[station_group]["latest_traffic_ts"]

    SYNC_STATE[station_group] = {
        "status": status,
        "progress_pct": pct,
        "done_hours": done_hours,
        "total_hours": total_hours,
        "message": message,
        "latest_traffic_ts": latest_iso,
    }
    try:
        get_supabase().table("sync_status").upsert(
            {
                "station_group": station_group,
                "status": status,
                "progress_pct": pct,
                "done_hours": done_hours,
                "total_hours": total_hours,
                "message": message,
                "latest_traffic_ts": latest_iso,
                "updated_at": to_kst_iso(now_kst()),
            },
            on_conflict="station_group",
        ).execute()
    except Exception as e:
        logger.error(f"[{station_group}] sync_status DB 기록 실패: {e}")


def refresh_weather_for_station(station_group: str) -> int:
    """보간과 마지막 영업일의 24시 집계에 필요한 예보까지 저장합니다."""
    cfg = STATION_CONFIG[station_group]
    t0 = now_kst().replace(minute=0, second=0, microsecond=0)
    t_start = t0 - timedelta(hours=PAST_WEATHER_HOURS)
    t_end = t0 + timedelta(hours=FUTURE_WEATHER_HOURS)

    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": cfg["lat"],
        "longitude": cfg["lon"],
        "hourly": "temperature_2m,precipitation,relative_humidity_2m,wind_speed_10m,snow_depth,snowfall",
        "wind_speed_unit": "ms",
        "timezone": "Asia/Seoul",
        "past_days": 3,
        "forecast_days": 4,
    }

    resp = requests.get(url, params=params, timeout=10.0)
    resp.raise_for_status()
    payload = resp.json()
    if payload.get("hourly_units", {}).get("snow_depth") != "m":
        raise RuntimeError(f"[{station_group}] Open-Meteo 적설 깊이 단위를 확인할 수 없습니다.")
    hourly = payload.get("hourly", {})

    times = hourly.get("time", [])
    temps = hourly.get("temperature_2m", [])
    rains = hourly.get("precipitation", [])
    hums = hourly.get("relative_humidity_2m", [])
    winds = hourly.get("wind_speed_10m", [])
    snow_depth = hourly.get("snow_depth", [])
    # Snowfall is fresh snowfall (cm per hour), not snow depth (m).
    # If unavailable, preserve NULL instead of inventing a zero snowfall.
    snowfall = hourly.get("snowfall")
    if (payload.get("hourly_units", {}).get("snowfall") != "cm" or
            not isinstance(snowfall, list) or len(snowfall) != len(times)):
        logger.warning("[%s] 시간별 강설량 누락 또는 단위 불일치", station_group)
        snowfall = [None] * len(times)
    if not times or any(len(values) != len(times) for values in (temps, rains, hums, winds, snow_depth)):
        raise RuntimeError(f"[{station_group}] Open-Meteo 시간별 배열이 누락되었거나 길이가 다릅니다.")

    now_iso = to_kst_iso(now_kst())
    records = []
    for i, t_str in enumerate(times):
        dt = datetime.fromisoformat(t_str).replace(tzinfo=KST)
        if t_start <= dt <= t_end:
            records.append(
                {
                    "station_group": station_group,
                    "ts": dt.isoformat(),
                    "temp_c": float(temps[i]) if temps[i] is not None else None,
                    "rain_mm": float(rains[i]) if rains[i] is not None else None,
                    "humidity_pct": float(hums[i]) if hums[i] is not None else None,
                    "wind_ms": float(winds[i]) if winds[i] is not None else None,
                    "snow_cm": float(snow_depth[i]) * 100.0 if snow_depth[i] is not None else None,
                    "snowfall_cm": float(snowfall[i]) if snowfall[i] is not None else None,
                    "updated_at": now_iso,
                }
            )

    if not records:
        raise RuntimeError(f"[{station_group}] Open-Meteo 응답에 유효한 시간대가 없습니다.")

    database = get_supabase()
    database.table("weather_hourly").upsert(records, on_conflict="station_group,ts").execute()
    database.table("weather_hourly").delete().eq("station_group", station_group).lt("ts", to_kst_iso(t_start)).execute()
    database.table("weather_hourly").delete().eq("station_group", station_group).gt("ts", to_kst_iso(t_end)).execute()
    logger.info(f"[{station_group}] 기상 갱신 완료: {records[0]['ts']} ~ {records[-1]['ts']} ({len(records)}시간)")
    return len(records)


def refresh_all_weather() -> None:
    for group in STATION_CONFIG:
        try:
            refresh_weather_for_station(group)
        except Exception as e:
            logger.error(f"[{group}] 기상 갱신 실패: {e}")


def fetch_seoul_vol_hour(spot_num: str, target_dt: datetime, timeout: float = 5.0) -> Dict[str, float]:
    api_key = os.getenv("SEOUL_API_KEY")
    if not api_key:
        raise RuntimeError("서울시 도로 교통량을 수집하려면 SEOUL_API_KEY가 필요합니다.")
    ymd = target_dt.strftime("%Y%m%d")
    hh = target_dt.strftime("%H")
    url = f"http://openapi.seoul.go.kr:8088/{api_key}/xml/VolInfo/1/100/{spot_num}/{ymd}/{hh}/"

    io_map = {"1": "유입", "2": "유출", "유입": "유입", "유출": "유출"}
    sums: Dict[str, float] = {}
    counts: Dict[str, int] = {}

    try:
        resp = requests.get(url, timeout=timeout)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)

        code_el = root.find(".//RESULT/CODE")
        if code_el is not None and code_el.text != "INFO-000":
            return {}

        for row in root.findall(".//row"):
            # XML 실제 태그명이 소문자(<io_type>, <vol>)이므로 수정
            io_text = row.findtext("io_type") or row.findtext("IO_TYPE") or ""
            vol_text = row.findtext("vol") or row.findtext("VOL") or ""
            io_label = io_map.get(io_text.strip())
            vol_raw = vol_text.strip()
            if not io_label or not vol_raw:
                continue
            try:
                vol_val = float(vol_raw)
            except ValueError:
                continue

            col_name = f"{spot_num}_{io_label}"
            sums[col_name] = sums.get(col_name, 0.0) + vol_val
            counts[col_name] = counts.get(col_name, 0) + 1
    except (requests.RequestException, ET.ParseError) as exc:
        logger.error("OpenAPI 호출 실패 (%s, %s %s시): %s", spot_num, ymd, hh, type(exc).__name__)
        return {}

    return {k: sums[k] for k in sums if counts.get(k, 0) > 0}


def is_valid_traffic_value(value) -> bool:
    try:
        number = float(value)
        return bool(np.isfinite(number) and number > 0)
    except (TypeError, ValueError, OverflowError):
        return False


def get_existing_traffic_rows(table_name: str, t_start: datetime, t_end: datetime,
                              columns) -> Dict[datetime, dict]:
    # Page explicitly so a database row limit cannot hide older records.
    existing = {}
    offset = 0
    while True:
        res = (get_supabase().table(table_name)
               .select(",".join(["ts", *columns]))
               .gte("ts", to_kst_iso(t_start))
               .lte("ts", to_kst_iso(t_end))
               .order("ts").range(offset, offset + 199).execute())
        rows = res.data or []
        if not rows:
            break
        for row in rows:
            dt = datetime.fromisoformat(row["ts"].replace("Z", "+00:00")).astimezone(KST)
            existing[dt.replace(minute=0, second=0, microsecond=0)] = row
        offset += len(rows)
    return existing


def get_existing_traffic_timestamps(table_name: str, t_start: datetime, t_end: datetime) -> Set[datetime]:
    return set(get_existing_traffic_rows(table_name, t_start, t_end, []))


def prune_old_traffic_rows(table_name: str, t_start: datetime) -> None:
    get_supabase().table(table_name).delete().lt("ts", to_kst_iso(t_start)).execute()


def sync_traffic_for_station(station_group: str, is_startup: bool = False) -> None:
    lock = SYNC_LOCKS[station_group]
    if not lock.acquire(blocking=False):
        logger.info(f"[{station_group}] 이미 교통량 동기화가 진행 중입니다.")
        return

    try:
        cfg = STATION_CONFIG[station_group]
        table_name = cfg["traffic_table"]
        model_to_db = {v: k for k, v in cfg["db_to_model_col"].items()}

        t_latest = get_latest_available_traffic_hour()
        history_hours = traffic_history_hours(load_forecast_spec(cfg["input_model"]))
        t_start = t_latest - timedelta(hours=history_hours)
        required_hours = [t_start + timedelta(hours=i) for i in range(history_hours + 1)]
        total_req = len(required_hours)

        columns = list(cfg["db_to_model_col"])
        existing_rows = get_existing_traffic_rows(table_name, t_start, t_latest, columns)
        missing_hours = [h for h in required_hours
                         if any(not is_valid_traffic_value(existing_rows.get(h, {}).get(c))
                                for c in columns)]
        done_count = total_req - len(missing_hours)

        if not missing_hours:
            prune_old_traffic_rows(table_name, t_start)
            update_sync_status(station_group, "ready", total_req, total_req, "서비스 준비 완료", t_latest)
            logger.info(f"[{station_group}] {total_req}시간 교통량 충족 완료 (추가 호출 0건)")
            return

        if is_startup:
            update_sync_status(
                station_group,
                "loading",
                done_count,
                total_req,
                f"로딩중: 과거 교통량 데이터를 불러오는 중입니다 ({done_count}/{total_req}시간)",
                t_latest,
            )

        logger.info(f"[{station_group}] 교통량 동기화 시작 | 부족: {len(missing_hours)}시간")
        last_call_time = 0.0
        batch_records: List[dict] = []

        for idx, dt in enumerate(missing_hours, start=1):
            row_payload: Dict[str, Optional[float] | str] = {
                "ts": to_kst_iso(dt),
                "fetched_at": to_kst_iso(now_kst()),
            }
            for db_col in cfg["db_to_model_col"]:
                row_payload[db_col] = existing_rows.get(dt, {}).get(db_col)

            for spot in cfg["spots"]:
                needed = {db_col for model_col, db_col in model_to_db.items()
                          if model_col.startswith(spot + "_")
                          and not is_valid_traffic_value(row_payload[db_col])}
                if not needed:
                    continue
                elapsed = time.monotonic() - last_call_time
                if elapsed < MIN_API_INTERVAL_SEC:
                    time.sleep(MIN_API_INTERVAL_SEC - elapsed)

                last_call_time = time.monotonic()
                fetched = fetch_seoul_vol_hour(spot, dt)
                for model_col, val in fetched.items():
                    if model_to_db.get(model_col) in needed and is_valid_traffic_value(val):
                        row_payload[model_to_db[model_col]] = val

            existing_rows[dt] = row_payload
            batch_records.append(row_payload)
            if all(is_valid_traffic_value(row_payload[c]) for c in columns):
                done_count += 1

            if len(batch_records) >= 10 or idx == len(missing_hours):
                get_supabase().table(table_name).upsert(batch_records, on_conflict="ts").execute()
                batch_records.clear()

                if is_startup and idx < len(missing_hours):
                    update_sync_status(
                        station_group,
                        "loading",
                        done_count,
                        total_req,
                        f"로딩중: 과거 교통량 데이터를 불러오는 중입니다 ({done_count}/{total_req}시간)",
                        t_latest,
                    )

        from traffic_auto_impute import repair_traffic_rows

        def fallback(ts, column):
            if station_group not in IMPUTERS:
                IMPUTERS[station_group] = FallbackImputerWrapper(Path(cfg["imputer_path"]))
            return IMPUTERS[station_group].get_value(pd.Timestamp(ts).tz_localize(None), column)

        repaired, unresolved = repair_traffic_rows(
            required_hours, existing_rows, cfg["db_to_model_col"], fallback,
            to_kst_iso(now_kst()),
        )
        for offset in range(0, len(repaired), 50):
            get_supabase().table(table_name).upsert(
                repaired[offset:offset + 50], on_conflict="ts"
            ).execute()
        done_count = total_req - unresolved
        logger.info("[%s] 자동 결측 보정: %s시간 수정, %s시간 미해결",
                    station_group, len(repaired), unresolved)
        prune_old_traffic_rows(table_name, t_start)
        # Keep existing API readiness semantics: the model supports missing values.
        remaining = total_req - done_count
        message = (f"서비스 준비 완료 (재수집 필요: {remaining}시간)"
                   if remaining else "서비스 준비 완료")
        update_sync_status(station_group, "ready", done_count, total_req, message, t_latest)
        logger.info(f"[{station_group}] 교통량 동기화 완료 | 유효: {done_count}/{total_req}시간 | 재수집 필요: {remaining}시간")

    except Exception as e:
        logger.exception(f"[{station_group}] 교통량 동기화 오류: {e}")
        update_sync_status(
            station_group,
            "error",
            SYNC_STATE[station_group]["done_hours"],
            SYNC_STATE[station_group]["total_hours"],
            f"동기화 오류: {e}",
        )
    finally:
        lock.release()


def hourly_scheduled_job() -> None:
    logger.info("=== [정시 스케줄러] 기상 재등록 & 교통량 슬라이딩 갱신 시작 ===")
    refresh_all_weather()
    for group in STATION_CONFIG:
        if SYNC_STATE[group]["status"] == "ready":
            sync_traffic_for_station(group, is_startup=False)


def fetch_hourly_rows(
    table: str,
    column_mapping: dict[str, str],
    start: pd.Timestamp,
    end: pd.Timestamp,
    station_group: Optional[str] = None,
) -> pd.DataFrame:
    query = get_supabase().table(table).select(",".join(["ts", *column_mapping]))
    if station_group is not None:
        query = query.eq("station_group", station_group)
    rows = query.gte("ts", to_kst_iso(start)).lte("ts", to_kst_iso(end)).order("ts").execute().data or []
    if not rows:
        raise ForecastDataUnavailable(f"Supabase {table}에 요청 시간대 데이터가 없습니다.")

    frame = pd.DataFrame.from_records(rows)
    index = pd.to_datetime(frame.pop("ts"), format="ISO8601", utc=True).dt.tz_convert(KST).dt.tz_localize(None)
    frame.index = index
    frame = frame[list(column_mapping)].rename(columns=column_mapping)
    frame = frame.loc[~frame.index.duplicated(keep="last")].sort_index()
    return frame.apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan)


def load_forecast_inputs(station: str, horizon_hours: int) -> ForecastInputs:
    spec = load_forecast_spec(station)
    max_horizon = spec["baseline_and_residual_architecture"]["max_horizon"]
    if not 1 <= horizon_hours <= max_horizon:
        raise ValueError(f"예측 범위는 1~{max_horizon}시간입니다.")

    group = STATION_GROUPS[station]
    cfg = STATION_CONFIG[group]
    origin = pd.Timestamp(get_latest_available_traffic_hour()).tz_localize(None)
    traffic_start = origin - pd.Timedelta(hours=traffic_history_hours(spec))
    weather_start, weather_end = weather_window(origin, horizon_hours, spec)
    weather_cols = set(spec["serving_input_contract"]["required_weather_columns"])
    weather_mapping = {key: col for key, col in WEATHER_DB_COLUMNS.items() if col in weather_cols}
    try:
        traffic_raw = fetch_hourly_rows(cfg["traffic_table"], cfg["db_to_model_col"], traffic_start, origin)
        weather_raw = fetch_hourly_rows("weather_hourly", weather_mapping, weather_start, weather_end, group)
    except ForecastDataUnavailable:
        raise
    except Exception as exc:
        raise ForecastDataUnavailable("Supabase에서 모델 입력을 읽지 못했습니다.") from exc

    traffic = prepare_traffic(traffic_raw, origin, spec)
    raw_weather, weather = prepare_weather(weather_raw, origin, horizon_hours, spec)
    notices = [EVENT_EXCLUSION_NOTICE]
    window = spec["serving_input_contract"]["history_and_forecast_window"]
    traffic_start = origin - pd.Timedelta(hours=window["past_traffic_lookback_hours"])
    traffic_missing = int(traffic.loc[traffic_start:].isna().sum().sum())
    if traffic_missing:
        notices.append(f"[교통량] 최대 4시간 전방 채움 후 {traffic_missing}개 셀이 결측입니다.")
    weather_start = origin - pd.Timedelta(hours=window["past_weather_lookback_hours"])
    limit = spec["timeline_and_missing_value_rules"]["missing_value_imputation"]["weather_columns"]["limit"]
    last_required_hour = weather_end - pd.Timedelta(hours=limit)
    weather_missing = int(weather.loc[weather_start:last_required_hour].isna().sum().sum())
    if weather_missing:
        notices.append(f"[기상] 시간별 보간 후 {weather_missing}개 셀이 결측입니다.")
    return ForecastInputs(origin, traffic, raw_weather, weather, notices)


def load_serving_dataframes(station_group: str) -> Tuple[pd.DataFrame, pd.DataFrame, List[str]]:
    station = STATION_CONFIG[station_group]["input_model"]
    inputs = load_forecast_inputs(station, 48)
    traffic = inputs.traffic.loc[inputs.origin - pd.Timedelta(hours=LOOKBACK_TRAFFIC_HOURS):]
    return traffic, inputs.weather, inputs.notices


def load_station_predictions(station: str, horizon_hours: int) -> tuple[ForecastInputs, pd.DataFrame]:
    model = load_forecast_model(station)
    inputs = load_forecast_inputs(station, horizon_hours)
    return inputs, predict_forecast(model, inputs, horizon_hours)


import forecast_latest


def publish_subway(station):
    group = "gangnam" if station == "gangnam_line2" else STATION_GROUPS[station]
    if SYNC_STATE[group]["status"] != "ready" or SYNC_LOCKS[group].locked():
        return
    expected = get_latest_available_traffic_hour()
    if SYNC_STATE[group]["latest_traffic_ts"] != to_kst_iso(expected):
        return
    forecast_latest.publish(ui_database(), station, expected,
                            lambda: compute_station_predictions(station, 48))


def publish_parking3():
    now = now_kst()
    origin = now.replace(minute=0, second=0, microsecond=0)
    db = ui_database()
    forecast_latest.publish(db, "yeouido_parking3", origin,
                            lambda: parking3.predict(parking3.recent(db, now), now))


scheduler = BackgroundScheduler(timezone=KST)


@asynccontextmanager
async def lifespan(app: FastAPI):
    ui = TrafficSnapshots(STATION_CONFIG, ui_database, get_latest_available_traffic_hour)
    app.state.traffic_ui = ui
    ui_task = asyncio.create_task(ui.run())
    # Existing startup weather refresh also must not block the UI task.
    await asyncio.to_thread(refresh_all_weather)

    for group in STATION_CONFIG:
        threading.Thread(
            target=sync_traffic_for_station,
            args=(group, True),
            daemon=True,
        ).start()

    scheduler.add_job(
        hourly_scheduled_job,
        trigger="cron",
        minute=2,
        id="hourly_weather_and_traffic_sync",
        replace_existing=True,
    )
    # Independent jobs: one failed model must not block the other services.
    for station in (*STATION_GROUPS, "gangnam_line2"):
        scheduler.add_job(publish_subway, "interval", seconds=60, args=[station],
                          id="publish_" + station, max_instances=1, coalesce=True,
                          next_run_time=now_kst(), replace_existing=True)
    for name, job in (("parking3", publish_parking3),
                      ("parking1", lambda: parking1.publish_latest(ui_database()))):
        scheduler.add_job(job, "interval", seconds=60, id="publish_" + name,
                          max_instances=1, coalesce=True, next_run_time=now_kst(),
                          replace_existing=True)
    scheduler.start()
    try:
        yield
    finally:
        ui.stop.set()
        await ui_task
        scheduler.shutdown(wait=False)


app = FastAPI(title="서울 지하철 혼잡도 실시간 데이터 백엔드", lifespan=lifespan)

# Separate client and bounded HTTP timeout for read-only UI queries.
@cache
def ui_database():
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"],
                         options=ClientOptions(postgrest_client_timeout=10))


install_web(app, lambda: get_supabase())
parking3.install(app, ui_database)
parking1.install(app, ui_database)
app.state.traffic_ui = TrafficSnapshots(STATION_CONFIG, ui_database, get_latest_available_traffic_hour)


@app.get("/api/traffic/latest")
async def get_latest_ui_traffic():
    return app.state.traffic_ui.snapshot()


from line2_service import router as line2_router
app.include_router(line2_router)


@app.get("/api/status")
def get_all_status():
    overall = "ready" if all(v["status"] == "ready" for v in SYNC_STATE.values()) else "loading"
    if any(v["status"] == "error" for v in SYNC_STATE.values()):
        overall = "error"
    return {"overall_status": overall, "stations": SYNC_STATE}


@app.get("/api/predict-inputs/{station_group}")
def get_station_ready_inputs(station_group: str):
    if station_group not in STATION_CONFIG:
        raise HTTPException(status_code=404, detail="station_group은 'yeouido' 또는 'gangnam'이어야 합니다.")

    st = SYNC_STATE[station_group]
    if st["status"] != "ready":
        return JSONResponse(
            status_code=202,
            content={
                "status": st["status"],
                "loading": True,
                "progress_pct": st["progress_pct"],
                "message": st["message"],
            },
        )

    try:
        tr_df, w_df, notices = load_serving_dataframes(station_group)
    except ForecastDataUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    latest = tr_df.iloc[-1]
    return {
        "status": "ready",
        "loading": False,
        "station": STATION_CONFIG[station_group]["label"],
        "traffic_window": {
            "start": tr_df.index.min().isoformat(),
            "end": tr_df.index.max().isoformat(),
            "hours": len(tr_df),
        },
        "weather_window": {
            "start": w_df.index.min().isoformat(),
            "end": w_df.index.max().isoformat(),
            "hours": len(w_df),
        },
        "notices": notices,
        "latest_traffic_sample": {
            col: round(float(value), 1) if pd.notna(value) else None
            for col, value in latest.items()
        },
    }


StationChoice = Annotated[str, PathParam(json_schema_extra={"enum": [*STATION_GROUPS, "gangnam_line2"]})]


def compute_station_predictions(station: str, horizon_hours: int):
    if station == "gangnam_line2":
        from line2_service import get_line2
        return get_line2(horizon_hours)
    if station not in STATION_GROUPS:
        raise HTTPException(404, "등록되지 않은 노선입니다.")
    from calendar_utils import CalendarUnavailable
    try:
        inputs, forecast = load_station_predictions(station, horizon_hours)
    except (ForecastDataUnavailable, CalendarUnavailable) as exc:
        logger.warning("[%s] %s", station, exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    spec = load_forecast_spec(station)
    return {
        "station": station,
        "label": spec["station_label"],
        "origin_ts": to_kst_iso(inputs.origin),
        "notices": inputs.notices,
        "forecasts": forecast.assign(
            target_ts=[to_kst_iso(ts) for ts in forecast.index]
        ).to_dict(orient="records"),
    }


@app.get("/api/predict/{station}")
def get_station_predictions(station: StationChoice, horizon_hours: int = Query(default=6, ge=1, le=48)):
    if station not in (*STATION_GROUPS, "gangnam_line2"):
        raise HTTPException(404, "등록되지 않은 노선입니다.")
    return forecast_latest.read(ui_database(), station, horizon_hours,
                                get_latest_available_traffic_hour())


@app.get("/api/predict-single/{station}")
def get_single_prediction(station: StationChoice, hours_ahead: int = Query(default=1, ge=1, le=48)):
    """Return only the requested lead time, relative to the model's origin."""
    result = get_station_predictions(station, hours_ahead)
    if isinstance(result, JSONResponse):
        return result
    forecasts = result["forecasts"]
    if len(forecasts) != hours_ahead:
        raise HTTPException(status_code=503, detail="Unexpected forecast length")
    return {**result, "hours_ahead": hours_ahead, "forecasts": forecasts[-1:]}
