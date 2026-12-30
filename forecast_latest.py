"""Request-driven latest-only forecast cache."""
import logging
import math
from threading import Lock
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException

TABLE = "forecast_latest"
LOG = logging.getLogger(__name__)


def stamp(value):
    t = datetime.fromisoformat(value) if isinstance(value, str) else value
    if t.tzinfo is None:
        raise ValueError("Forecast timestamps must include timezone")
    return t


def latest(db, station):
    rows = db.table(TABLE).select("*").eq("service_id", station).limit(1).execute().data
    return rows[0] if rows else None


def validate(station, origin, points):
    parking = station == "yeouido_parking3"
    if len(points) != (6 if parking else 48):
        raise ValueError("Incomplete forecast")
    for h, point in enumerate(points, 1):
        if stamp(point["target_ts"]) != origin + timedelta(hours=h):
            raise ValueError("Non-contiguous forecast")
        for key in (["available"] if parking else ["boarding_pred", "alighting_pred"]):
            value = point[key]
            if not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError("Invalid forecast value")
            if parking and (type(value) is not int or value > 785):
                raise ValueError("Invalid parking count")


def publish(db, station, expected, compute, version="v1"):
    old = latest(db, station)
    if old and (stamp(old["origin_ts"]) > expected or
                (stamp(old["origin_ts"]) == expected and old["model_version"] == version)):
        return False
    result = compute()
    if not isinstance(result, dict):
        raise RuntimeError("Forecast input unavailable")
    origin = stamp(result["origin_ts"])
    if origin != expected:
        return False  # retry when the expected input is ready
    if result.get("model_version", version) != version:
        raise ValueError("Unexpected model version")
    points = result["forecasts"]
    validate(station, origin, points)
    metadata = {k: v for k, v in result.items() if k not in ("forecasts", "origin_ts")}
    row = dict(service_id=station, model_version=version,
               origin_ts=origin.isoformat(), issued_at=datetime.now(timezone.utc).isoformat(),
               horizon_hours=len(points), forecasts=points, metadata=metadata)
    db.table(TABLE).upsert(row, on_conflict="service_id").execute()
    LOG.info("Published %s %s", station, origin)
    return True


def read(db, station, horizon, expected):
    try:
        row = latest(db, station)
        if row is None:
            raise HTTPException(503, "저장된 예측 결과가 아직 없습니다.")
        origin = stamp(row["origin_ts"])
        validate(station, origin, row["forecasts"])
        if not 1 <= horizon <= len(row["forecasts"]):
            raise HTTPException(422, "예측 범위 오류")
        # Supabase may serialize timestamptz as UTC. Preserve KST API convention.
        return {**row["metadata"], "origin_ts": origin.astimezone(expected.tzinfo).isoformat(),
                "issued_at": row["issued_at"], "model_version": row["model_version"],
                "stale": origin < expected, "forecasts": row["forecasts"][:horizon]}
    except HTTPException:
        raise
    except Exception:
        LOG.exception("Forecast read failed: %s", station)
        raise HTTPException(503, "저장된 예측 결과 조회 실패") from None


_LOCKS = {station: Lock() for station in (
    "yeouido_line5", "yeouido_line9", "gangnam_line2",
    "gangnam_shinbundang", "yeouido_parking3")}


def ensure(db, station, horizon, expected_clock, compute, version):
    """Serialize cache misses; never replace a valid result with a failed one."""
    with _LOCKS[station]:
        expected = expected_clock()
        try:
            publish(db, station, expected, lambda: compute(expected), version)
        except Exception:
            LOG.exception("Forecast refresh failed: %s", station)
        result = read(db, station, horizon, expected_clock())
        if result["model_version"] != version:
            raise HTTPException(503, "현재 모델 버전의 예측 결과가 없습니다.")
        return result
