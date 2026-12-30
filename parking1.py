"""Hourly Yeouido lot 1 API-driven publisher."""
import logging
import os
from datetime import datetime, timedelta

from parking_data import KST, TABLE, dt
from threading import Lock

_publish_lock = Lock()

VERSION = "park1-uncapped-v2"
OUTPUT = "parking1_forecasts"
HOUR = timedelta(hours=1)


def hour(t):
    return t.astimezone(KST).replace(minute=0, second=0, microsecond=0)


def snapshot(db, origin, fields):
    rows = (db.table(OUTPUT).select(fields).eq("model_version", VERSION)
            .eq("origin_ts", origin.isoformat()).limit(1).execute().data)
    return rows[0] if rows else None


def select_rows(rows, now):
    """Use actual portal time, falling back to receipt time for legacy CSV."""
    origin = hour(now)
    best = {}
    for row in rows:
        value = row["available_spaces"]
        if value is None or value < 0:
            continue
        received = dt(row["checked_at"])
        stamp = dt(row["source_time"]) if row.get("source_time") else received
        if max(received, stamp) > now:
            continue
        slot = hour(stamp)
        if slot > origin:
            continue
        score = (abs(stamp - slot), received, stamp)
        if slot not in best or score < best[slot][0]:
            best[slot] = (score, dict(observedAt=slot.isoformat(),
                                      receivedAt=received.isoformat(), available=value))
    return best


def holidays(db, origin):
    from calendar_utils import read_year, validate_calendar
    days = set()
    for year in sorted({origin.year, (origin + timedelta(days=1)).year}):
        calendar = None
        if os.getenv("CALENDAR_SOURCE", "").lower() == "supabase":
            rows = db.table("annual_calendars").select("document").eq("year", year).execute().data
            if rows:
                calendar = validate_calendar(rows[0]["document"], year)
        else:
            calendar = read_year(year)
        if calendar:
            days.update(calendar[0]["kr_holidays"])
        else:
            import holidays as kr
            logging.warning("%s 관리자 달력 미등록, 한국 공휴일 패키지 사용", year)
            days.update(d.isoformat() for d in kr.KR(years=year))
    return sorted(days)


def build(db, now, model):
    origin = hour(now)
    if snapshot(db, origin, "origin_ts"):
        return None
    first = min(origin.replace(hour=0), origin - 3 * HOUR)
    # ts is the crawler's half-hour bucket. Include the preceding bucket.
    rows = (db.table(TABLE).select("checked_at,source_time,available_spaces")
            .eq("lot_id", "yeouido_1").gte("ts", (first - HOUR).isoformat())
            .lte("ts", now.isoformat()).lte("checked_at", now.isoformat())
            .order("ts").execute().data)
    best = select_rows(rows, now)
    if origin not in best:
        logging.warning("해당 시간대 관측 없음 %s, 발행 생략", origin)
        return None
    previous = snapshot(db, origin - HOUR, "base_forecasts")
    args = dict(observations=[best[t][1] for t in sorted(best) if t >= first],
                holidays=holidays(db, origin), issued_at=now.isoformat(),
                previous_base=previous["base_forecasts"] if previous else [])
    result = model(**args)
    base = result["baseForecasts"]
    points = result["points"]
    if (result["modelVersion"] != VERSION or dt(result["originAt"]) != origin
            or len(points) != 6 or len(base) != 6):
        raise ValueError("모델 응답 형식 오류")
    forecasts = []
    for h, (point, raw) in enumerate(zip(points, base), 1):
        target = origin + h * HOUR
        if (point["hour"] != h or dt(point["targetAt"]) != target
                or dt(raw["targetAt"]) != target or dt(raw["originAt"]) != origin
                or raw["modelVersion"] != VERSION or type(point["available"]) is not int
                or point["available"] < 0):
            raise ValueError("예측 시각 또는 수량 오류")
        forecasts.append(dict(hours_ahead=h, target_ts=target.isoformat(),
                              available=point["available"]))
    score, observation = best[origin]
    return dict(model_version=VERSION, origin_ts=origin.isoformat(), issued_at=now.isoformat(),
                observation_time=score[2].isoformat(), checked_at=observation["receivedAt"],
                observed=observation["available"], forecasts=forecasts, base_forecasts=base)


def publish(db, now, model):
    row = build(db, now, model)
    if row is None:
        return False
    inserted = db.table(OUTPUT).upsert(
        row, on_conflict="model_version,origin_ts", ignore_duplicates=True
    ).execute().data
    return bool(inserted)


def publish_latest(db):
    from parking1_model import forecast
    with _publish_lock:
        return publish(db, datetime.now(KST), forecast)


def install(app, database):
    from fastapi import HTTPException
    from fastapi.responses import JSONResponse
    from parking1_model import forecast

    fields = "origin_ts,issued_at,observation_time,checked_at,observed,forecasts"

    @app.get("/api/predict/yeouido_parking1")
    def forecast_parking1():
        try:
            db = database()
            with _publish_lock:
                now = datetime.now(KST)
                origin = hour(now)
                try:
                    if not snapshot(db, origin, "origin_ts"):
                        publish(db, now, forecast)
                except Exception:
                    logging.exception("1주차장 신규 예측 실패, 이전 결과 조회")
            rows = (db.table(OUTPUT).select(fields).eq("model_version", VERSION)
                    .lte("origin_ts", origin.isoformat()).order("origin_ts", desc=True)
                    .limit(1).execute().data)
            row = rows[0] if rows else None
            stale = row is None or dt(row["origin_ts"]) != origin
        except Exception:
            logging.exception("1주차장 예측 실행 또는 조회 오류")
            raise HTTPException(503, "1주차장 모델 환경 및 저장소를 확인하세요.") from None
        if not row:
            raise HTTPException(503, "이번 정각의 유효 관측이 아직 없습니다.")
        return JSONResponse(dict(lot=1, model_version=VERSION, stale=stale, **row),
                            headers={"Cache-Control": "no-store"})
