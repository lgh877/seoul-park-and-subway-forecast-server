import logging
import os
import threading
import time
import xml.etree.ElementTree as ET
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
from zoneinfo import ZoneInfo

import joblib
import numpy as np
import pandas as pd
import requests
from apscheduler.schedulers.background import BackgroundScheduler
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from supabase import Client, create_client

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("SubwayDataBackend")

BASE_DIR = Path(__file__).resolve().parent
KST = ZoneInfo("Asia/Seoul")

SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_KEY"]
SEOUL_API_KEY = os.environ["SEOUL_API_KEY"]

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

LOOKBACK_TRAFFIC_HOURS = 504
PAST_WEATHER_HOURS = 49
FUTURE_WEATHER_HOURS = 54
MIN_API_INTERVAL_SEC = 0.2

EVENT_EXCLUSION_NOTICE = (
    "[안내] 규모 예측이 불가능한 비정형 대형 행사(집회·마라톤 등)는 "
    "모델링 범위에서 제외되어 실제 혼잡도와 차이가 발생할 수 있습니다."
)

STATION_CONFIG = {
    "yeouido": {
        "label": "여의도 [5·9호선]",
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
        "weather_model_cols": ["기온(°C)", "강수량(mm)", "습도(%)"],
        "imputer_path": BASE_DIR / "models" / "traffic_fallback_imputer.joblib",
    },
    "gangnam": {
        "label": "강남 [신분당선]",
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
        "weather_model_cols": ["기온(°C)", "강수량(mm)", "풍속(m/s)", "습도(%)"],
        "imputer_path": BASE_DIR / "models" / "gangnam_traffic_fallback_imputer.joblib",
    },
}

SYNC_LOCKS = {k: threading.Lock() for k in STATION_CONFIG}
SYNC_STATE = {
    k: {
        "status": "loading",
        "progress_pct": 0.0,
        "done_hours": 0,
        "total_hours": LOOKBACK_TRAFFIC_HOURS + 1,
        "message": "로딩중: 과거 교통량 데이터 확인 중...",
        "latest_traffic_ts": None,
    }
    for k in STATION_CONFIG
}


def now_kst() -> datetime:
    return datetime.now(KST)


def get_latest_available_traffic_hour(now: Optional[datetime] = None) -> datetime:
    """분을 버림한 기준에서 1시간 전 시각 반환 (예: 16:30 -> 15:00+09:00)"""
    now = now or now_kst()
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
        d_type = _classify_day_type(ts, self.kr_holidays, self.kr_myeongjeol)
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
        supabase.table("sync_status").upsert(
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
    """Open-Meteo에서 과거 49h ~ 미래 +54h 기상 조회 후 기존 데이터 삭제·재등록"""
    cfg = STATION_CONFIG[station_group]
    t0 = now_kst().replace(minute=0, second=0, microsecond=0)
    t_start = t0 - timedelta(hours=PAST_WEATHER_HOURS)
    t_end = t0 + timedelta(hours=FUTURE_WEATHER_HOURS)

    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": cfg["lat"],
        "longitude": cfg["lon"],
        "hourly": "temperature_2m,precipitation,relative_humidity_2m,wind_speed_10m",
        "wind_speed_unit": "ms",
        "timezone": "Asia/Seoul",
        "past_days": 3,
        "forecast_days": 4,
    }

    resp = requests.get(url, params=params, timeout=10.0)
    resp.raise_for_status()
    hourly = resp.json().get("hourly", {})

    times = hourly.get("time", [])
    temps = hourly.get("temperature_2m", [])
    rains = hourly.get("precipitation", [])
    hums = hourly.get("relative_humidity_2m", [])
    winds = hourly.get("wind_speed_10m", [])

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
                    "updated_at": now_iso,
                }
            )

    if not records:
        raise RuntimeError(f"[{station_group}] Open-Meteo 응답에 유효한 시간대가 없습니다.")

    supabase.table("weather_hourly").delete().eq("station_group", station_group).execute()
    supabase.table("weather_hourly").insert(records).execute()
    logger.info(f"[{station_group}] 기상 갱신 완료: {records[0]['ts']} ~ {records[-1]['ts']} ({len(records)}시간)")
    return len(records)


def refresh_all_weather() -> None:
    for group in STATION_CONFIG:
        try:
            refresh_weather_for_station(group)
        except Exception as e:
            logger.error(f"[{group}] 기상 갱신 실패: {e}")


def fetch_seoul_vol_hour(spot_num: str, target_dt: datetime, timeout: float = 5.0) -> Dict[str, float]:
    ymd = target_dt.strftime("%Y%m%d")
    hh = target_dt.strftime("%H")
    url = f"http://openapi.seoul.go.kr:8088/{SEOUL_API_KEY}/xml/VolInfo/1/100/{spot_num}/{ymd}/{hh}/"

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
    except Exception as e:
        logger.error(f"OpenAPI 호출 실패 ({spot_num}, {ymd} {hh}시): {e}")
        return {}

    return {k: sums[k] for k in sums if counts.get(k, 0) > 0}


def get_existing_traffic_timestamps(table_name: str, t_start: datetime, t_end: datetime) -> Set[datetime]:
    res = (
        supabase.table(table_name)
        .select("ts")
        .gte("ts", to_kst_iso(t_start))
        .lte("ts", to_kst_iso(t_end))
        .execute()
    )
    existing = set()
    for r in res.data or []:
        dt = datetime.fromisoformat(r["ts"].replace("Z", "+00:00")).astimezone(KST)
        existing.add(dt.replace(minute=0, second=0, microsecond=0))
    return existing


def prune_old_traffic_rows(table_name: str, t_start: datetime) -> None:
    supabase.table(table_name).delete().lt("ts", to_kst_iso(t_start)).execute()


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
        t_start = t_latest - timedelta(hours=LOOKBACK_TRAFFIC_HOURS)
        required_hours = [t_start + timedelta(hours=i) for i in range(LOOKBACK_TRAFFIC_HOURS + 1)]
        total_req = len(required_hours)

        existing_set = get_existing_traffic_timestamps(table_name, t_start, t_latest)
        missing_hours = [h for h in required_hours if h not in existing_set]
        done_count = total_req - len(missing_hours)

        if not missing_hours:
            prune_old_traffic_rows(table_name, t_start)
            update_sync_status(station_group, "ready", total_req, total_req, "서비스 준비 완료", t_latest)
            logger.info(f"[{station_group}] 505시간 교통량 충족 완료 (추가 호출 0건)")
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
                row_payload[db_col] = None

            for spot in cfg["spots"]:
                elapsed = time.monotonic() - last_call_time
                if elapsed < MIN_API_INTERVAL_SEC:
                    time.sleep(MIN_API_INTERVAL_SEC - elapsed)

                last_call_time = time.monotonic()
                fetched = fetch_seoul_vol_hour(spot, dt)
                for model_col, val in fetched.items():
                    if model_col in model_to_db:
                        row_payload[model_to_db[model_col]] = val

            batch_records.append(row_payload)
            done_count += 1

            if len(batch_records) >= 10 or idx == len(missing_hours):
                supabase.table(table_name).upsert(batch_records, on_conflict="ts").execute()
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

        prune_old_traffic_rows(table_name, t_start)
        update_sync_status(station_group, "ready", total_req, total_req, "서비스 준비 완료", t_latest)
        logger.info(f"[{station_group}] 교통량 동기화 및 오래된 데이터 정리 완료")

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


def load_serving_dataframes(station_group: str) -> Tuple[pd.DataFrame, pd.DataFrame, List[str]]:
    cfg = STATION_CONFIG[station_group]
    t_latest = get_latest_available_traffic_hour()
    t_start = t_latest - timedelta(hours=LOOKBACK_TRAFFIC_HOURS)

    tr_res = (
        supabase.table(cfg["traffic_table"])
        .select("*")
        .gte("ts", to_kst_iso(t_start))
        .lte("ts", to_kst_iso(t_latest))
        .order("ts")
        .execute()
    )
    tr_df = pd.DataFrame(tr_res.data or [])
    if tr_df.empty:
        raise ValueError(f"[{station_group}] Supabase 교통량 테이블이 비어 있습니다.")

    tr_df["ts"] = pd.to_datetime(tr_df["ts"], utc=True).dt.tz_convert(KST).dt.tz_localize(None)
    tr_df = tr_df.set_index("ts").rename(columns=cfg["db_to_model_col"])
    model_tr_cols = list(cfg["db_to_model_col"].values())

    full_tr_idx = pd.date_range(
        start=t_start.replace(tzinfo=None),
        end=t_latest.replace(tzinfo=None),
        freq="1h",
    )
    tr_df = tr_df.reindex(full_tr_idx)[model_tr_cols]

    notices: List[str] = [EVENT_EXCLUSION_NOTICE]
    tr_df[model_tr_cols] = tr_df[model_tr_cols].ffill(limit=4)

    imputer = IMPUTERS.get(station_group)
    imputed_counts: Dict[str, int] = {}
    recent_imputed: List[str] = []
    recent_cutoff = t_latest.replace(tzinfo=None) - timedelta(hours=3)

    for col in model_tr_cols:
        na_mask = tr_df[col].isna()
        if not na_mask.any():
            continue
        na_times = tr_df.index[na_mask]
        if imputer and imputer.available:
            for ts in na_times:
                tr_df.at[ts, col] = imputer.get_value(ts, col)
        imputed_counts[col] = len(na_times)
        if any(ts >= recent_cutoff for ts in na_times):
            recent_imputed.append(col)

    if imputed_counts:
        total_cells = sum(imputed_counts.values())
        detail = ", ".join([f"{k}({v}h)" for k, v in imputed_counts.items()])
        warn_msg = (
            f"[{cfg['label']} 주의: 교통량 장기 결측 보정 적용] 총 {total_cells}개 시점-지점 구간이 "
            f"4시간 초과 결측되어 (월·평일/주말/명절·시) 평상시 추이값으로 대체되었습니다. "
            f"실시간 변동성 미반영으로 오차가 커질 수 있습니다. ({detail})"
        )
        logger.warning(warn_msg)
        notices.append(warn_msg)

        if recent_imputed:
            recent_msg = (
                f"[{cfg['label']} 주의: 최근 3시간 실시간 교통량 결측] 직전 구간({', '.join(recent_imputed)})에 "
                f"보정값이 사용되어 단기(+1~6시간) 예측 정확도가 낮을 수 있습니다."
            )
            logger.warning(recent_msg)
            notices.append(recent_msg)

    w_res = (
        supabase.table("weather_hourly")
        .select("ts,temp_c,rain_mm,humidity_pct,wind_ms")
        .eq("station_group", station_group)
        .order("ts")
        .execute()
    )
    w_df = pd.DataFrame(w_res.data or [])
    if w_df.empty:
        raise ValueError(f"[{station_group}] Supabase 기상 테이블이 비어 있습니다.")

    w_df["ts"] = pd.to_datetime(w_df["ts"], utc=True).dt.tz_convert(KST).dt.tz_localize(None)
    w_df = w_df.set_index("ts").rename(
        columns={
            "temp_c": "기온(°C)",
            "rain_mm": "강수량(mm)",
            "humidity_pct": "습도(%)",
            "wind_ms": "풍속(m/s)",
        }
    )
    w_cols = cfg["weather_model_cols"]
    w_df = w_df[w_cols].interpolate(method="linear", limit=4)

    return tr_df, w_df, notices


scheduler = BackgroundScheduler(timezone=KST)


@asynccontextmanager
async def lifespan(app: FastAPI):
    for group, cfg in STATION_CONFIG.items():
        IMPUTERS[group] = FallbackImputerWrapper(cfg["imputer_path"])

    refresh_all_weather()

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
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(title="서울 지하철 혼잡도 실시간 데이터 백엔드", lifespan=lifespan)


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

    tr_df, w_df, notices = load_serving_dataframes(station_group)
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
        "latest_traffic_sample": tr_df.iloc[-1].round(1).to_dict(),
    }