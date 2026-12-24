"""Import observed station weather from an authorized CSV into Supabase."""
import argparse
import math
import sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main

parser=argparse.ArgumentParser()
parser.add_argument("csv_path")
parser.add_argument("--source", required=True, help="관측 자료 출처")
args=parser.parse_args()
frame=pd.read_csv(args.csv_path)
columns=["ts","temp_c","humidity_pct","wind_ms","rain_mm","snow_cm"]
if any(col not in frame for col in columns):
    raise ValueError("필수 CSV 열: " + ", ".join(columns))
frame=frame[columns].copy()
for col in columns[1:]:
    frame[col]=pd.to_numeric(frame[col],errors="raise")
if frame.isna().any().any():
    raise ValueError("실측 결측을 0으로 대체하지 말고 해당 행을 제외하세요.")
if not frame[columns[1:]].map(math.isfinite).all().all():
    raise ValueError("기상 수치는 유한해야 합니다.")
if ((~frame.humidity_pct.between(0,100)) | (frame.wind_ms < 0) |
    (frame.rain_mm < 0) | (frame.snow_cm < 0)).any():
    raise ValueError("습도와 강수·적설·풍속 범위를 확인하세요.")
if any(pd.Timestamp(v).tzinfo is None for v in frame.ts):
    raise ValueError("각 시각에 UTC 오프셋을 명시하세요.")
times=pd.to_datetime(frame.pop("ts"),utc=True,format="ISO8601")
if (times.dt.minute.ne(0) | times.dt.second.ne(0)).any():
    raise ValueError("시각은 정시여야 합니다.")
frame.insert(0,"ts",[t.isoformat() for t in times])
frame["station_group"]="gangnam"
frame["source"]=args.source
rows=frame.to_dict(orient="records")
for i in range(0,len(rows),50):
    main.get_supabase().table("weather_observations_hourly").upsert(
        rows[i:i+50],on_conflict="station_group,ts").execute()
print(f"기상 실측 {len(rows)}건 저장")
