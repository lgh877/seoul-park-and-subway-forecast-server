"""Supabase inputs and FastAPI handlers for Gangnam line 2."""
import math
import pandas as pd
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from line2_inference import feels_like, predict

router = APIRouter()
TRAFFIC = {"d35_in":"유입_차량수", "d35_out":"유출_차량수"}
WEATHER = {"temp_c":"temp_c", "humidity_pct":"humidity_pct", "wind_ms":"wind_ms",
           "rain_mm":"rain_mm", "snow_cm":"snow_cm"}

def parse_hour(value):
    if not isinstance(value, str):
        raise ValueError("시각은 오프셋이 포함된 ISO 8601 문자열이어야 합니다.")
    ts = pd.Timestamp(value)
    if ts.tzinfo is None or ts.minute or ts.second or ts.microsecond or ts.nanosecond:
        raise ValueError("시각은 오프셋이 포함된 정시여야 합니다.")
    return ts.tz_convert("Asia/Seoul").tz_localize(None)

def weather_values(row, ts):
    try:
        vals = [float(row[c]) for c in WEATHER]
    except (KeyError, TypeError, ValueError):
        return None
    t,rh,wind,rain,snow=vals
    apparent=feels_like(t,rh,wind,ts.month)
    if not all(math.isfinite(x) for x in [apparent,rain,snow]) or rain < 0 or snow < 0:
        return None
    return [apparent,rain,snow]

def load_inputs(as_of=None):
    # Imported lazily to keep existing stations independent.
    import main
    now_limit=pd.Timestamp(main.get_latest_available_traffic_hour()).tz_localize(None)
    if as_of is not None and as_of > now_limit:
        raise ValueError("기준 시각은 이용 가능한 이전 정시여야 합니다.")
    end=as_of if as_of is not None else now_limit
    # Include time for a weather reporting delay before origin.
    start=end-pd.Timedelta(hours=576)
    try:
        traffic=main.fetch_hourly_rows("traffic_gangnam_hourly",TRAFFIC,start,end)
        weather=main.fetch_hourly_rows("weather_hourly",WEATHER,
                                      end-pd.Timedelta(hours=72),end,"gangnam")
    except Exception as exc:
        raise RuntimeError("교통량 또는 Open-Meteo 기상 테이블을 읽을 수 없습니다.") from exc
    traffic=traffic.mask(~traffic.apply(lambda s: s.ge(0) & s.map(math.isfinite)))
    candidates=[as_of] if as_of is not None else sorted(traffic.index.intersection(weather.index),reverse=True)
    for origin in candidates:
        if origin not in traffic.index or origin not in weather.index or traffic.loc[origin].isna().all():
            continue
        values=weather_values(weather.loc[origin],origin)
        history=traffic.loc[:origin]
        if values is not None and not history.empty and history.index.min() <= origin-pd.Timedelta(hours=504):
            return origin,history,values
    raise RuntimeError("504시간 D-35 이력과 기준 시각의 유효한 기온·습도·풍속·강수·적설이 필요합니다.")

def error(status, code, message):
    return JSONResponse(status_code=status,content={"code":code,"message":message,"detail":message})

@router.post("/api/v1/stations/0222/forecasts")
async def post_line2(request: Request):
    try:
        body=await request.json()
        if not isinstance(body,dict) or not isinstance(body.get("target_times"),list):
            raise ValueError("target_times 배열이 필요합니다.")
        times=[parse_hour(v) for v in body["target_times"]]
        if not 1 <= len(times) <= 48 or len(set(times)) != len(times):
            raise ValueError("target_times는 중복 없는 1~48개 시각이어야 합니다.")
        as_of=parse_hour(body["as_of"]) if "as_of" in body else None
    except (ValueError,TypeError,OverflowError):
        return error(400,"INVALID_REQUEST","요청 본문과 시간대를 포함한 정시를 확인하세요.")
    import main
    from forecast_latest import read
    from fastapi import HTTPException
    from starlette.concurrency import run_in_threadpool
    try:
        result = await run_in_threadpool(lambda: read(main.ui_database(), "gangnam_line2", 48,
                                                       main.get_latest_available_traffic_hour()))
    except HTTPException as exc:
        return error(exc.status_code,"INPUT_UNAVAILABLE",str(exc.detail))
    origin = parse_hour(result["origin_ts"])
    if as_of is not None and as_of != origin:
        return error(422,"ORIGIN_UNAVAILABLE","최신 예측 기준시각만 조회할 수 있습니다.")
    if any(not 1 <= (t-origin)/pd.Timedelta(hours=1) <= 48 for t in times):
        return error(422,"TARGET_OUT_OF_RANGE","목표 시각은 기준 시각에서 1~48시간 이내여야 합니다.")
    predictions = []
    for t in sorted(times):
        row = result["forecasts"][int((t-origin)/pd.Timedelta(hours=1))-1]
        predictions.append({k:v for k,v in row.items() if k not in
                            ("target_ts", "boarding_pred", "alighting_pred", "horizon")})
    return {"station_id":"0222","as_of":result["origin_ts"],"predictions":predictions,
            "stale":result["stale"]}

def get_line2(horizon_hours: int=6):
    if not 1 <= horizon_hours <= 48:
        return error(422,"TARGET_OUT_OF_RANGE","horizon_hours는 1~48이어야 합니다.")
    try:
        origin,traffic,weather=load_inputs()
    except RuntimeError as exc:
        return error(503,"INPUT_UNAVAILABLE",str(exc))
    targets=pd.date_range(origin+pd.Timedelta(hours=1),periods=horizon_hours,freq="h")
    from calendar_utils import CalendarUnavailable
    try:
        forecasts=predict(traffic,weather,origin,targets)
    except CalendarUnavailable as exc:
        return error(503,"CALENDAR_UNAVAILABLE",str(exc))
    # Keep the original Korean fields for existing consumers.
    for row in forecasts:
        row.update(target_ts=row["예측시각"], boarding_pred=row["승차인원예측"],
                   alighting_pred=row["하차인원예측"], horizon=f"+{row['예측시차']}h")
    return {"station":"gangnam_line2","label":"강남역 2호선","notices":[], "origin_ts":origin.tz_localize("Asia/Seoul").isoformat(),
            "forecasts":forecasts}
