"""Yeouido P3 v2: verified base estimator; optional corrections require source data."""
import hashlib
import logging
import math
import threading
import time
from datetime import datetime, timedelta
from functools import cache
from pathlib import Path
from statistics import median

import joblib
import pandas as pd
from parking_data import KST, client, dt, history, read_csv, save
from fastapi import HTTPException
from fastapi.responses import JSONResponse

from calendar_utils import CalendarUnavailable, read_year
import parking3_inputs as inputs

MODEL = Path(__file__).resolve().parent / "models" / "parking3_v2.joblib"
SHA = "134d046e6b24b0e6eaa3b8582d9490ea06475836a65bc2aa9724995282f8e710"
HOURS = (1, 2, 3, 4, 5, 6)
CAP = 785
FEATURES = ["현재", "1시간 변화량", "2시간 변화량", "시각 sin", "시각 cos",
            "시각 sin2", "시각 cos2", "전날목표", "전주목표", "전날대비",
            "유형수준", "유형변화", "유형편차", *[f"목표요일{k}" for k in range(7)], "목표공휴일"]
log = logging.getLogger(__name__)


class Unavailable(Exception):
    pass


@cache
def model_groups():
    if not MODEL.is_file():
        raise Unavailable("3주차장 모델 파일이 설치되지 않았습니다.")
    with MODEL.open("rb") as f:
        if hashlib.sha256(f.read()).hexdigest() != SHA:
            raise Unavailable("3주차장 모델 파일 버전을 확인하세요.")
        f.seek(0)
        bundle = joblib.load(f)
    # The v2 bundle is nested by horizon and variant; it contains no road
    # profile or the preprocessing/postprocessing functions from 모델.py.
    road = FEATURES + ["여의서로 목표", "여의서로 변화"]
    schemas = {"최종 모델": FEATURES, "도로": road,
               "교통량": road + ["전날 하루 교통비", "전날 저녁 교통비"]}
    try:
        groups = bundle["models"]
        for h in HOURS:
            for variant, columns in schemas.items():
                if list(groups[h][variant].feature_names_in_) != columns:
                    raise ValueError(f"{h}h: {variant}")
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        raise Unavailable("3주차장 v2 모델 입력 명세가 일치하지 않습니다.") from exc
    return groups


def models():
    return {h: model_groups()[h]["최종 모델"] for h in HOURS}


def holidays(first, last):
    result = {"2026-12-25", "2027-01-01"}
    for year in range(first.year, last.year + 1):
        supplied = read_year(year)
        if supplied:
            result.update(supplied[0]["kr_holidays"])
        elif year > 2026 and last.date().isoformat() > "2027-01-01":
            raise Unavailable(f"{year}년 관리자 달력 미등록")
    return result


def features(values, at, h, special):
    hour, day = timedelta(hours=1), timedelta(days=1)
    target = at + h * hour
    now = values[at]
    angle = 2 * math.pi * (at.hour + at.minute / 60) / 24
    shift = (target.date() - at.date()).days

    def kind(d):
        # 4 = weekday, 5 = Saturday, 6 = Sunday or public holiday
        return 6 if d.isoformat() in special else max(4, d.weekday())

    # Select five matching calendar days before discarding incomplete pairs.
    pairs = []
    matched = 0
    first = min(values).date()
    for k in range(1 + shift, (at.date() - first).days + 1):
        a, b = at - k * day, target - k * day
        if kind(b.date()) != kind(target.date()) or (shift and kind(a.date()) != kind(at.date())):
            continue
        matched += 1
        if a in values and b in values:
            pairs.append((values[a], values[b]))
        if matched == 5:
            break
    history = [-1] * 3
    if len(pairs) >= 2:
        history = [median(b for a, b in pairs), median(b-a for a, b in pairs),
                   now - median(a for a, b in pairs)]
    row = [now, now-values[at-hour], now-values[at-2*hour],
           math.sin(angle), math.cos(angle), math.sin(2*angle), math.cos(2*angle),
           values.get(target-day, -1), values.get(target-7*day, -1),
           now-values[at-day] if at-day in values else -1, *history,
           *[int(target.weekday() == k) for k in range(7)], int(target.date().isoformat() in special)]
    return pd.DataFrame([row], columns=FEATURES, dtype=float)


def fill_previous_hours(values, rows, at, seen):
    """Fill a missing 1h/2h-old reading with the mean of the readings 30 minutes
    before and after it. The origin itself must always be a real observation."""
    half = timedelta(minutes=30)
    known = {dt(r["slot"]): max(0, min(CAP, int(r["available"])))
             for r in rows if dt(r["seen"]) <= seen}
    filled = []
    for k in (1, 2):
        t = at - timedelta(hours=k)
        if t not in values and t - half in known and t + half in known:
            values[t] = (known[t - half] + known[t + half]) / 2
            filled.append(t.isoformat())
    return filled


def predict(rows, now, special=None):
    # Keep the crawler's half-hour data and the /current endpoint intact.
    # Only prediction origins are restricted to actual hourly observations.
    origin = now.replace(minute=0, second=0, microsecond=0)
    obs = {dt(r["slot"]): r for r in rows
           if dt(r["slot"]) <= origin and dt(r["seen"]) <= now
           and dt(r["slot"]).minute == 0 and dt(r["slot"]).second == 0
           and dt(r["slot"]).microsecond == 0}
    if origin not in obs:
        raise Unavailable("3주차장 이번 정각의 유효 관측이 없습니다. 수집 상태를 확인하세요.")
    at = origin
    seen = dt(obs[at]["seen"])
    values = {t: max(0, min(CAP, int(r["available"]))) for t, r in obs.items() if dt(r["seen"]) <= seen}
    # Before the closure filter, so that excluded hours are never filled in.
    filled = fill_previous_hours(values, rows, at, seen)
    if filled:
        log.warning("P3 missing hourly readings filled from half-hour data: %s", filled)
    # The documented road closure is excluded from reference history only
    # for origins on or after Dec 24; never delete the original observations.
    closure_start = datetime(2026, 12, 23, 18, tzinfo=KST)
    closure_end = datetime(2026, 12, 24, tzinfo=KST)
    if at >= closure_end:
        values = {t: v for t, v in values.items() if not closure_start <= t < closure_end}
    if any(at-timedelta(hours=k) not in values for k in (1, 2)):
        raise Unavailable("3주차장 1·2시간 전 관측이 부족합니다. 연속 수집 후 다시 시도하세요.")
    if special is None:
        special = holidays(min(values), at + timedelta(hours=6))
    predictions = []
    estimators = model_groups()
    weather, cars = inputs.context(at, special)
    variant = "base_only"
    for h in HOURS:
        x = features(values, at, h, special)
        target = at + timedelta(hours=h)
        name = "최종 모델"
        try:
            x["여의서로 목표"], x["여의서로 변화"] = inputs.road_values(at, target, special)
            name = "도로"
            variant = "road"
        except (OSError, ValueError, KeyError, IndexError):
            log.exception("P3 road profile unavailable")
        result = values[at] + float(estimators[h][name].predict(x)[0])
        if not math.isfinite(result):
            raise Unavailable("3주차장 모델이 유효하지 않은 값을 반환했습니다.")
        result = max(0, min(CAP, result))
        if result < values[at]:
            result = values[at] + (result-values[at])*inputs.rate(at,target,special,weather,cars)
        predictions.append(dict(hours_ahead=h, target_ts=(at+timedelta(hours=h)).isoformat(),
                                available=round(max(0, min(CAP, result)))))
    return dict(lot=3, capacity=CAP, origin_ts=at.isoformat(), observed=values[at],
                forecasts=predictions, model_version="parking3_v2", model_variant=variant,
                filled_hours=filled)


def recent(db, now):
    return history(db, "yeouido_3", now)


def install(app, database):
    from forecast_latest import ensure

    @app.get("/api/predict/yeouido_parking{lot}/current")
    def current(lot: int):
        if lot not in (1, 3):
            raise HTTPException(404, "미등록 주차장")
        now = datetime.now(KST)
        try:
            rows = history(database(), f"yeouido_{lot}", now, latest=True)
        except Exception:
            log.exception("Parking observation unavailable")
            raise HTTPException(503, "주차 관측 조회 실패") from None
        if not rows:
            raise HTTPException(503, "최근 관측이 없습니다.")
        row = rows[0]
        return JSONResponse(dict(lot=lot, observed=row["available"], origin_ts=row["slot"],
                                 checked_at=row["seen"], stale=now-dt(row["slot"]) >= timedelta(hours=1)),
                            headers={"Cache-Control": "no-store"})

    @app.get("/api/predict/yeouido_parking3")
    def forecast_parking3():
        db = database()
        def compute(expected):
            now = datetime.now(KST)
            return predict(recent(db, now), now)
        return JSONResponse(ensure(db, "yeouido_parking3", 6,
                                   lambda: datetime.now(KST).replace(minute=0, second=0, microsecond=0),
                                   compute, "parking3_v2"),
                            headers={"Cache-Control": "no-store"})


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["import", "check", "collect", "predict", "probe"])
    parser.add_argument("csv", nargs="?")
    args = parser.parse_args()
    if args.action in ("import", "check"):
        if not args.csv:
            parser.error("CSV 경로가 필요합니다.")
        records = read_csv(args.csv)
        if args.action == "import":
            print("신규·보완", save(client(), records))
        else:
            rows = [dict(slot=r["ts"], seen=r["checked_at"], available=r["available_spaces"])
                    for r in records if r["lot_id"] == "yeouido_3"]
            if not rows:
                parser.error("3주차장 관측 누락")
            hourly = [r for r in rows if dt(r["slot"]).minute == 0]
            if not hourly:
                parser.error("3주차장 정각 관측 누락")
            latest = max(hourly, key=lambda r: dt(r["slot"]))
            print(predict(rows, max(dt(latest["slot"]), dt(latest["seen"])),
                          {"2026-12-25", "2027-01-01"}))
    elif args.action in ("probe", "collect"):
        from parking_crawler import collect, fetch
        if args.action == "probe":
            print(fetch()[0])
        else:
            collect(client())
    else:
        now = datetime.now(KST)
        print(predict(recent(client(), now), now))
