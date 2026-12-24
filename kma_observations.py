"""Optional hourly observed-weather sync from KMA API Hub."""
import logging
import os
import re
from datetime import timedelta
import pandas as pd
import requests

log = logging.getLogger(__name__)
URL = "https://apihub.kma.go.kr/api/typ01/url/kma_sfctm3.php"

def parse_kma_text(text, station):
    header = None
    help_names = {}
    result = []
    for line in text.splitlines():
        line=line.strip()
        if line.startswith("#"):
            fields=line.lstrip("# ").split()
            info=re.match(r"^#\s*(\d+)\s+(\S+)", line)
            if info:
                help_names[int(info.group(1))] = info.group(2)
            if ("TM" in fields or "YYMMDDHHMI" in fields) and "STN" in fields:
                header=fields
            continue
        if not line or header is None:
            continue
        fields=line.split()
        if help_names and set(range(1, len(fields)+1)).issubset(help_names):
            header=[help_names[i] for i in range(1,len(fields)+1)]
        if len(fields)<len(header):
            continue
        row=dict(zip(header,fields))
        if row.get("STN") != str(station):
            continue
        try:
            ts=pd.to_datetime(row.get("TM",row.get("YYMMDDHHMI")),format="%Y%m%d%H%M")
            vals=[float(row[k]) for k in ("TA","HM","WS","RN","SD_TOT")]
            t,rh,wind,rain,snow=vals
        except (KeyError,ValueError):
            continue
        if ts.minute or t <= -90 or not 0 <= rh <= 100 or wind < 0 or rain < 0 or snow < 0:
            continue
        result.append(dict(station_group="gangnam",ts=ts.tz_localize("Asia/Seoul").isoformat(),
                           temp_c=t,humidity_pct=rh,wind_ms=wind,rain_mm=rain,snow_cm=snow,
                           source=f"KMA ASOS {station}"))
    return result

def sync_kma_observations():
    import main
    key=os.getenv("KMA_API_KEY")
    if not key:
        log.warning("KMA_API_KEY가 없어 강남 2호선 기상 실측 갱신을 건너뜁니다.")
        return 0
    station=os.getenv("KMA_ASOS_STATION", "108")
    end=main.get_latest_available_traffic_hour()
    start=end-timedelta(hours=72)
    try:
        res=requests.get(URL,params={"tm1":start.strftime("%Y%m%d%H%M"),
            "tm2":end.strftime("%Y%m%d%H%M"),"stn":station,"help":"1","authKey":key},timeout=20)
        res.raise_for_status()
        records=parse_kma_text(res.text,station)
        if not records:
            log.warning("KMA 실측의 필수 요소가 없어 저장하지 않았습니다.")
            return 0
        for i in range(0,len(records),50):
            main.get_supabase().table("weather_observations_hourly").upsert(
                records[i:i+50],on_conflict="station_group,ts").execute()
        return len(records)
    except Exception as exc:
        # Do not print request URLs containing API keys.
        log.error("KMA 실측 갱신 실패: %s",type(exc).__name__)
        return 0
