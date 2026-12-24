"""Inference for the supplied Gangnam line 2 model."""
import json
from functools import lru_cache
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from calendar_utils import calendar_rules

ROOT = Path(__file__).resolve().parent / "models"
PREFIX = "gangnam_line2_filled_traffic_weather_residual"

@lru_cache(maxsize=1)
def load_model():
    spec = json.loads((ROOT / (PREFIX + "_spec.json")).read_text(encoding="utf-8"))
    bundle = joblib.load(ROOT / (PREFIX + ".joblib"))
    cols = spec["feature_matrix_schema"]["ordered_columns"]
    if (bundle["schema_version"] != spec["artifact_files"]["bundle_schema_version"] or
        bundle["feature_columns"] != cols or len(cols) != 39 or
        set(bundle["models"]) != {0, 1} or any(m.n_features_in_ != len(cols) for m in bundle["models"].values())):
        raise ValueError("강남 2호선 모델과 명세가 일치하지 않습니다.")
    return spec, bundle

def feels_like(t, rh, wind, month):
    if not all(np.isfinite(v) for v in (t, rh, wind)) or not 0 <= rh <= 100 or wind < 0:
        return np.nan
    if 5 <= month <= 9:
        tw = (t*np.arctan(.151977*np.sqrt(rh+8.313659)) + np.arctan(t+rh) -
              np.arctan(rh-1.67633) + .00391838*rh**1.5*np.arctan(.023101*rh)-4.686035)
        return -.2442+.55399*tw+.45535*t-.0022*tw**2+.00278*tw*t+3
    if t <= 10 and wind >= 1.3:
        w = (wind*3.6)**.16
        return 13.12+.6215*t-11.37*w+.3965*t*w
    return t

def build_features(traffic, weather, origin, targets, spec):
    origin = pd.Timestamp(origin)
    targets = pd.DatetimeIndex(targets)
    if origin.tz is not None or targets.tz is not None:
        raise ValueError("입력 시각은 KST 기준 timezone-naive여야 합니다.")
    if traffic.index.has_duplicates or not traffic.index.is_monotonic_increasing:
        raise ValueError("교통량 시각의 중복 또는 정렬 오류")
    if traffic.empty or traffic.index.min() > origin - pd.Timedelta(hours=504):
        raise ValueError("504시간 교통량 이력이 부족합니다.")
    if origin not in traffic.index or traffic.loc[origin].isna().all():
        raise ValueError("기준 시각 교통량이 없습니다.")
    traffic = traffic.reindex(pd.date_range(origin-pd.Timedelta(hours=504), origin, freq="h"))
    weather = np.asarray(weather, dtype=float)
    if weather.shape != (3,) or not np.isfinite(weather).all() or (weather[1:] < 0).any():
        raise ValueError("체감온도·강수량·적설량 관측이 필요합니다.")
    years = range((targets.min()-pd.Timedelta(hours=28)).year, (targets.max()+pd.Timedelta(days=1)).year+1)
    rules, lunar = calendar_rules(years, line2=True)
    kr = rules["kr_holidays"]
    def dayoff(day): return int(day.weekday() >= 5 or day.isoformat() in kr)
    records=[]
    for target in targets:
        h_float = (target-origin)/pd.Timedelta(hours=1)
        if not 1 <= h_float <= 48 or h_float != int(h_float):
            raise ValueError("예측 시각은 기준 시각의 1~48시간 이후 정시여야 합니다.")
        h=int(h_float)
        date=(target-pd.Timedelta(hours=4)).date()
        common={"target_hour":target.hour, "day_of_week":date.weekday(),
                "month_sin":np.sin(2*np.pi*(date.month-1)/12),
                "month_cos":np.cos(2*np.pi*(date.month-1)/12),
                "is_holiday":int(date.isoformat() in kr), "is_lunar_holiday":int(date.isoformat() in lunar),
                "previous_day_off":dayoff(date-pd.Timedelta(days=1)),
                "next_day_off":dayoff(date+pd.Timedelta(days=1)), "horizon":h,
                "체감온도":weather[0], "강수량(mm)":weather[1], "적설(cm)":weather[2]}
        for channel,col in [("inflow","유입_차량수"),("outflow","유출_차량수")]:
            series=traffic[col]
            for lag in (0,1,2,24): common[f"{channel}_origin_lag_{lag}"]=series.get(origin-pd.Timedelta(hours=lag),np.nan)
            for win in (3,24,168):
                values=series.loc[origin-pd.Timedelta(hours=win-1):origin]
                common[f"{channel}_origin_mean_{win}"]=values.mean() if values.count()==win else np.nan
            for lag in (24,48,72,168,336,504):
                ref=target-pd.Timedelta(hours=lag)
                common[f"{channel}_target_lag_{lag}"]=series.get(ref,np.nan) if ref <= origin else np.nan
        for direction in (0,1): records.append(dict(common,direction=direction,day_type=dayoff(date),target=target))
    return pd.DataFrame.from_records(records)

def predict(traffic, weather, origin, targets):
    spec,bundle=load_model()
    features=build_features(traffic,weather,origin,targets,spec)
    cols=bundle["feature_columns"]
    prediction=np.zeros(len(features),dtype=int)
    for kind,model in bundle["models"].items():
        mask=features.day_type.eq(kind).to_numpy()
        if mask.any():
            matrix=features.loc[mask,cols].astype("float32")
            base=np.rint(np.maximum(0,model.predict(matrix)))
            correction=[]
            cal=bundle["residual_calibration"]
            for row in features.loc[mask].itertuples(index=False):
                idx={"day_type":row.day_type,"관측 시간대":row.target.hour,"시차 구간":int(np.searchsorted([6,12,24,48],row.horizon,side="left")),"direction":row.direction}
                value=cal["fallback_correction"]
                for levels,table in zip(cal["group_levels"],cal["median_tables"]):
                    x=table.get(tuple(idx[k] for k in levels),np.nan)
                    if pd.notna(x): value=float(x); break
                correction.append(value)
            prediction[mask]=np.rint(np.maximum(0,base+correction)).astype(int)
    features["prediction"]=prediction
    rows=[]
    for target,group in features.groupby("target",sort=True):
        by=group.set_index("direction")
        rows.append({"예측시차":int(by.loc[0,"horizon"]), "예측시각":target.tz_localize("Asia/Seoul").isoformat(),
                     "승차인원예측":int(by.loc[0,"prediction"]), "하차인원예측":int(by.loc[1,"prediction"]),
                     "적용모델":bundle["day_type_labels"][int(by.loc[0,"day_type"])]})
    return rows
