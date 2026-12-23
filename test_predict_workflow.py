import json
import os
from datetime import timedelta
from pathlib import Path
from typing import Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd

from main import (
    EVENT_EXCLUSION_NOTICE,
    IMPUTERS,
    KST,
    LOOKBACK_TRAFFIC_HOURS,
    FallbackImputerWrapper,
    get_latest_available_traffic_hour,
    supabase,
    to_kst_iso,
)

BASE_DIR = Path(__file__).resolve().parent

STATION_ARTIFACTS = {
    "yeouido_line5": {
        "group": "yeouido",
        "label": "여의도 [5호선]",
        "bundle": BASE_DIR / "models" / "yeouido_line5_traffic_residual_models2.joblib",
        "spec": BASE_DIR / "models" / "yeouido_line5_traffic_residual_spec2.json",
        "has_wind": False,
    },
    "yeouido_line9": {
        "group": "yeouido",
        "label": "여의도 [9호선]",
        "bundle": BASE_DIR / "models" / "yeouido_line9_traffic_residual_models2.joblib",
        "spec": BASE_DIR / "models" / "yeouido_line9_traffic_residual_spec2.json",
        "has_wind": False,
    },
    "gangnam_shinbundang": {
        "group": "gangnam",
        "label": "강남 [신분당선]",
        "bundle": BASE_DIR / "models" / "gangnam_shinbundang_traffic_residual_models2.joblib",
        "spec": BASE_DIR / "models" / "gangnam_shinbundang_traffic_residual_spec2.json",
        "has_wind": True,
    },
}


def safe_nanmean_1d(arr: np.ndarray) -> float:
    return float(np.nanmean(arr)) if np.any(~np.isnan(arr)) else np.nan


def safe_nanmedian_1d(arr: np.ndarray) -> float:
    return float(np.nanmedian(arr)) if np.any(~np.isnan(arr)) else np.nan


def compute_holiday_streaks(biz_dates: pd.DatetimeIndex, holidays: set) -> Dict[pd.Timestamp, Tuple[int, int]]:
    uniq_days = pd.date_range(biz_dates.min() - timedelta(days=7), biz_dates.max() + timedelta(days=7), freq="D")
    is_hol = (uniq_days.dayofweek.isin((5, 6)) | uniq_days.strftime("%Y-%m-%d").isin(holidays)).astype(int)
    out = {}
    i = 0
    n = len(uniq_days)
    while i < n:
        if is_hol[i] == 1:
            j = i
            while j < n and is_hol[j] == 1:
                j += 1
            length = j - i
            for k in range(length):
                out[uniq_days[i + k]] = (length, k + 1)
            i = j
        else:
            out[uniq_days[i]] = (0, 0)
            i += 1
    return out


def select_bucket_name(spec: dict, h: int) -> str:
    for b in spec["baseline_and_residual_architecture"]["horizon_buckets"]:
        if b["h_min"] <= h <= b["h_max"]:
            return b["name"]
    raise ValueError(f"지원하지 않는 horizon 값입니다: {h}")


def get_baseline_pair(lookup: dict, bt: int, hol: int, hr: int) -> Tuple[float, float]:
    b_val = lookup.get("bt_hr_b", {}).get((bt, hr), lookup.get("hol_hr_b", {}).get((hol, hr), lookup.get("hr_b", {}).get(hr, 0.0)))
    a_val = lookup.get("bt_hr_a", {}).get((bt, hr), lookup.get("hol_hr_a", {}).get((hol, hr), lookup.get("hr_a", {}).get(hr, 0.0)))
    return float(b_val), float(a_val)


def load_station_timeline(station_key: str, spec: dict) -> Tuple[pd.DataFrame, List[str]]:
    from main import STATION_CONFIG

    meta = STATION_ARTIFACTS[station_key]
    group = meta["group"]
    cfg = STATION_CONFIG[group]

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
        raise RuntimeError(f"Supabase {cfg['traffic_table']} 테이블에 데이터가 없습니다.")

    tr_df["ts"] = pd.to_datetime(tr_df["ts"], utc=True).dt.tz_convert(KST).dt.tz_localize(None)
    tr_df = tr_df.set_index("ts").rename(columns=cfg["db_to_model_col"])

    req_tr_cols = spec["serving_input_contract"]["required_traffic_columns"]["all_traffic_cols"]
    full_idx = pd.date_range(start=t_start.replace(tzinfo=None), end=t_latest.replace(tzinfo=None), freq="1h")
    tr_df = tr_df.reindex(full_idx)[req_tr_cols]

    notices = [EVENT_EXCLUSION_NOTICE]
    zero_mask = tr_df[req_tr_cols] <= 0
    if zero_mask.any().any():
        tr_df[req_tr_cols] = tr_df[req_tr_cols].mask(zero_mask, np.nan)
    tr_df[req_tr_cols] = tr_df[req_tr_cols].ffill(limit=4)

    imputer = IMPUTERS.get(group) or FallbackImputerWrapper(cfg["imputer_path"])
    imputed_cnt = 0
    for col in req_tr_cols:
        na_times = tr_df.index[tr_df[col].isna()]
        if len(na_times) > 0 and imputer.available:
            for ts in na_times:
                tr_df.at[ts, col] = imputer.get_value(ts, col)
            imputed_cnt += len(na_times)
    if imputed_cnt > 0:
        notices.append(f"[주의] 교통량 4시간 초과 결측/0 이상치 {imputed_cnt}건이 평상시 추이값으로 보정되었습니다.")

    w_res = (
        supabase.table("weather_hourly")
        .select("ts,temp_c,rain_mm,humidity_pct,wind_ms")
        .eq("station_group", group)
        .order("ts")
        .execute()
    )
    w_df = pd.DataFrame(w_res.data or [])
    if w_df.empty:
        raise RuntimeError("Supabase weather_hourly 테이블에 데이터가 없습니다.")

    w_df["ts"] = pd.to_datetime(w_df["ts"], utc=True).dt.tz_convert(KST).dt.tz_localize(None)
    w_df = w_df.set_index("ts").rename(
        columns={
            "temp_c": "기온(°C)",
            "rain_mm": "강수량(mm)",
            "humidity_pct": "습도(%)",
            "wind_ms": "풍속(m/s)",
        }
    )
    w_cols = spec["serving_input_contract"]["required_weather_columns"]
    w_df = w_df.reindex(full_idx.union(w_df.index)).sort_index()[w_cols].interpolate(method="linear", limit=4)

    timeline = tr_df.join(w_df, how="outer")
    return timeline, notices


def build_feature_row(
    timeline: pd.DataFrame,
    spec: dict,
    orig_ts: pd.Timestamp,
    tgt_ts: pd.Timestamp,
    h: int,
    is_weekend: bool,
    has_wind: bool,
) -> Tuple[np.ndarray, int, int, int]:
    cal_rules = spec["calendar_and_holiday_rules"]
    holidays = set(cal_rules["kr_holidays"])
    myeongjeol = set(cal_rules["kr_myeongjeol"])
    dday = set(cal_rules["kr_myeongjeol_dday"])
    prev_d = set(cal_rules["kr_myeongjeol_prev"])
    next_d = set(cal_rules["kr_myeongjeol_next"])
    retail_closed = set(cal_rules["retail_closed_dates"])

    def calc_calendar(ts: pd.Timestamp) -> Dict[str, float]:
        cal_hr = ts.hour
        biz_date = (ts - timedelta(days=1)).normalize() if cal_hr == 0 else ts.normalize()
        op_hr = 24 if cal_hr == 0 else cal_hr
        b_str = biz_date.strftime("%Y-%m-%d")
        dow = biz_date.dayofweek
        is_hol = 1 if (dow in (5, 6) or b_str in holidays) else 0
        if b_str in dday:
            bt = 5
        elif b_str in prev_d:
            bt = 4
        elif b_str in myeongjeol:
            bt = 6
        elif b_str in holidays:
            bt = 3
        elif dow == 6:
            bt = 2
        elif dow == 5:
            bt = 1
        else:
            bt = 0

        prev_str = (biz_date - timedelta(days=1)).strftime("%Y-%m-%d")
        next_str = (biz_date + timedelta(days=1)).strftime("%Y-%m-%d")
        prev_hol = 1 if ((biz_date - timedelta(days=1)).dayofweek in (5, 6) or prev_str in holidays) else 0
        next_hol = 1 if ((biz_date + timedelta(days=1)).dayofweek in (5, 6) or next_str in holidays) else 0
        bridge = 1 if (is_hol == 0 and prev_hol == 1 and next_hol == 1) else 0

        return {
            "biz_date": biz_date,
            "op_hr": op_hr,
            "month": biz_date.month,
            "dow": dow,
            "doy": biz_date.dayofyear,
            "is_hol": is_hol,
            "bt": bt,
            "prev_hol": prev_hol,
            "next_hol": next_hol,
            "bridge": bridge,
            "is_myeongjeol": 1 if b_str in myeongjeol else 0,
            "is_dday": 1 if b_str in dday else 0,
            "is_prev": 1 if b_str in prev_d else 0,
            "is_next": 1 if b_str in next_d else 0,
            "retail_closed": 1 if b_str in retail_closed else 0,
        }

    orig_cal = calc_calendar(orig_ts)
    tgt_cal = calc_calendar(tgt_ts)
    streaks = compute_holiday_streaks(pd.DatetimeIndex([orig_cal["biz_date"], tgt_cal["biz_date"]]), holidays)
    streak_len, streak_pos = streaks[tgt_cal["biz_date"]]

    # 교통량 집계 및 lag
    in_cols = spec["serving_input_contract"]["required_traffic_columns"]["inflow_cols"]
    out_cols = spec["serving_input_contract"]["required_traffic_columns"]["outflow_cols"]
    tr_cols = spec["serving_input_contract"]["required_traffic_columns"]["all_traffic_cols"]

    in_arr = timeline[in_cols].to_numpy(dtype=np.float64)
    out_arr = timeline[out_cols].to_numpy(dtype=np.float64)
    total_in = np.where(np.any(~np.isnan(in_arr), axis=1), np.nansum(in_arr, axis=1), np.nan)
    total_out = np.where(np.any(~np.isnan(out_arr), axis=1), np.nansum(out_arr, axis=1), np.nan)
    total_tr = total_in + total_out
    net_in = total_in - total_out
    in_ratio = np.where(np.isnan(total_tr), np.nan, total_in / np.maximum(total_tr, 1.0))

    agg_df = pd.DataFrame(
        {
            "total_inflow": total_in,
            "total_outflow": total_out,
            "total_traffic": total_tr,
            "net_inflow": net_in,
            "inflow_ratio": in_ratio,
        },
        index=timeline.index,
    )

    tgt_pos = timeline.index.get_indexer([tgt_ts])[0]
    orig_pos = timeline.index.get_indexer([orig_ts])[0]

    feat: Dict[str, float] = {
        "운영시간": float(tgt_cal["op_hr"]),
        "op_sin": float(np.sin(2 * np.pi * tgt_cal["op_hr"] / 24.0)),
        "op_cos": float(np.cos(2 * np.pi * tgt_cal["op_hr"] / 24.0)),
        "월": float(tgt_cal["month"]),
        "요일": float(tgt_cal["dow"]),
        "doy_sin": float(np.sin(2 * np.pi * tgt_cal["doy"] / 365.25)),
        "doy_cos": float(np.cos(2 * np.pi * tgt_cal["doy"] / 365.25)),
        "전날_휴일여부": float(tgt_cal["prev_hol"]),
        "다음날_휴일여부": float(tgt_cal["next_hol"]),
        "징검다리_평일여부": float(tgt_cal["bridge"]),
        "휴일세부유형": float(tgt_cal["bt"]),
        "명절여부": float(tgt_cal["is_myeongjeol"]),
        "명절_당일여부": float(tgt_cal["is_dday"]),
        "명절_전날여부": float(tgt_cal["is_prev"]),
        "명절_다음날여부": float(tgt_cal["is_next"]),
        "상권_휴무여부": float(tgt_cal["retail_closed"]),
        "연휴_총길이": float(streak_len),
        "연휴_경과일수": float(streak_pos),
        "orig_휴일여부": float(orig_cal["is_hol"]),
        "orig_기준선유형": float(orig_cal["bt"]),
        "horizon_h": float(h),
    }

    # 기상 피처
    t_s = timeline["기온(°C)"]
    r_s = timeline["강수량(mm)"]
    h_s = timeline["습도(%)"]
    for col in ["기온(°C)", "강수량(mm)", "습도(%)"]:
        feat[col] = float(timeline[col].iloc[tgt_pos]) if tgt_pos >= 0 else np.nan
    if has_wind and "풍속(m/s)" in timeline.columns:
        feat["풍속(m/s)"] = float(timeline["풍속(m/s)"].iloc[tgt_pos]) if tgt_pos >= 0 else np.nan

    day_mask = timeline.index.normalize() == tgt_cal["biz_date"]
    day_t = t_s.loc[day_mask].to_numpy(dtype=np.float64)
    day_r = r_s.loc[day_mask].to_numpy(dtype=np.float64)
    day_h = h_s.loc[day_mask].to_numpy(dtype=np.float64)

    feat["일평균기온"] = safe_nanmean_1d(day_t)
    feat["일중앙기온"] = safe_nanmedian_1d(day_t)
    feat["일최저기온"] = float(np.nanmin(day_t)) if np.any(~np.isnan(day_t)) else np.nan
    feat["일최고기온"] = float(np.nanmax(day_t)) if np.any(~np.isnan(day_t)) else np.nan
    feat["일교차"] = feat["일최고기온"] - feat["일최저기온"]
    feat["일누적강수량"] = float(np.nansum(day_r)) if np.any(~np.isnan(day_r)) else 0.0
    feat["일최대시간강수량"] = float(np.nanmax(day_r)) if np.any(~np.isnan(day_r)) else 0.0
    feat["일평균습도"] = safe_nanmean_1d(day_h)
    feat["일중앙습도"] = safe_nanmedian_1d(day_h)
    if has_wind and "풍속(m/s)" in timeline.columns:
        day_w = timeline["풍속(m/s)"].loc[day_mask].to_numpy(dtype=np.float64)
        feat["일평균풍속"] = safe_nanmean_1d(day_w)

    prev_biz = tgt_cal["biz_date"] - timedelta(days=1)
    prev_day_r = r_s.loc[timeline.index.normalize() == prev_biz].to_numpy(dtype=np.float64)
    feat["전일_누적강수량"] = float(np.nansum(prev_day_r)) if np.any(~np.isnan(prev_day_r)) else 0.0

    r_zero = r_s.fillna(0.0)
    r_p1 = float(r_zero.iloc[tgt_pos - 1]) if tgt_pos >= 1 else 0.0
    r_p2 = float(r_zero.iloc[tgt_pos - 2]) if tgt_pos >= 2 else 0.0
    r_p3 = float(r_zero.iloc[tgt_pos - 3]) if tgt_pos >= 3 else 0.0
    r_n1 = float(r_zero.iloc[tgt_pos + 1]) if tgt_pos + 1 < len(r_zero) else 0.0
    r_n2 = float(r_zero.iloc[tgt_pos + 2]) if tgt_pos + 2 < len(r_zero) else 0.0
    r_n3 = float(r_zero.iloc[tgt_pos + 3]) if tgt_pos + 3 < len(r_zero) else 0.0

    feat["rain_prev3_sum"] = r_p1 + r_p2 + r_p3
    feat["rain_next3_sum"] = r_n1 + r_n2 + r_n3
    feat["rain_med_prev3"] = safe_nanmedian_1d(np.array([r_p1, r_p2, r_p3]))
    feat["rain_med_next3"] = safe_nanmedian_1d(np.array([r_n1, r_n2, r_n3]))
    feat["rain_prev12_sum"] = float(r_zero.iloc[max(0, tgt_pos - 11) : tgt_pos + 1].sum())
    feat["rain_prev24_sum"] = float(r_zero.iloc[max(0, tgt_pos - 23) : tgt_pos + 1].sum())
    feat["rain_prev48_sum"] = float(r_zero.iloc[max(0, tgt_pos - 47) : tgt_pos + 1].sum())

    th = spec.get("flood_thresholds") or spec["feature_engineering"]["flood_and_heavy_rain_features"]["thresholds"]
    feat["호우주의_여부"] = float(
        feat["rain_prev3_sum"] >= th["heavy_rain_3h_mm"]
        or feat["rain_prev12_sum"] >= th["heavy_rain_12h_mm"]
        or feat["일누적강수량"] >= th["heavy_rain_day_mm"]
    )
    feat["침수우려_여부"] = float(
        feat["rain_prev24_sum"] >= th["flood_risk_24h_mm"]
        or feat["rain_prev48_sum"] >= th["flood_risk_48h_mm"]
        or feat["일최대시간강수량"] >= th["flood_risk_1h_mm"]
    )
    feat["침수초과_강수량"] = max(0.0, feat["rain_prev48_sum"] - th["flood_risk_24h_mm"])

    t_tgt = float(t_s.iloc[tgt_pos])
    t_orig = float(t_s.iloc[orig_pos])
    r_tgt = float(r_s.iloc[tgt_pos])
    r_orig = float(r_s.iloc[orig_pos])
    h_tgt = float(h_s.iloc[tgt_pos])
    h_orig = float(h_s.iloc[orig_pos])

    feat["delta_temp"] = t_tgt - t_orig
    feat["delta_rain"] = r_tgt - r_orig
    feat["delta_hum"] = h_tgt - h_orig
    feat["path_temp_mean"] = safe_nanmean_1d(t_s.iloc[orig_pos : tgt_pos + 1].to_numpy(dtype=np.float64))
    feat["path_rain_sum"] = float(r_zero.iloc[orig_pos : tgt_pos + 1].sum())

    if has_wind and "풍속(m/s)" in timeline.columns:
        w_s = timeline["풍속(m/s)"]
        feat["delta_wind"] = float(w_s.iloc[tgt_pos]) - float(w_s.iloc[orig_pos])

    feat["더위_여부"] = np.nan if np.isnan(feat["일평균기온"]) else float(feat["일평균기온"] > 22.0)
    feat["더위_초과온도"] = max(0.0, feat["일평균기온"] - 22.0) if not np.isnan(feat["일평균기온"]) else np.nan
    feat["한파_여부"] = np.nan if np.isnan(feat["일평균기온"]) else float(feat["일평균기온"] <= 0.0)
    feat["강수여부"] = np.nan if np.isnan(r_tgt) else float(r_tgt > 0.0)
    feat["불쾌지수"] = 0.81 * t_tgt + 0.01 * h_tgt * (0.99 * t_tgt - 14.3) + 46.3

    t_p3 = float(t_s.iloc[tgt_pos - 3]) if tgt_pos >= 3 else np.nan
    t_n3 = float(t_s.iloc[tgt_pos + 3]) if tgt_pos + 3 < len(t_s) else np.nan
    t_p6 = float(t_s.iloc[tgt_pos - 6]) if tgt_pos >= 6 else np.nan
    t_n6 = float(t_s.iloc[tgt_pos + 6]) if tgt_pos + 6 < len(t_s) else np.nan
    feat["temp_chg_prev3"] = t_tgt - t_p3
    feat["temp_chg_next3"] = t_n3 - t_tgt
    feat["temp_chg_prev6"] = t_tgt - t_p6
    feat["temp_chg_next6"] = t_n6 - t_tgt
    feat["temp_vs_day_med"] = t_tgt - feat["일중앙기온"]

    # 교통량 lag & origin context
    lag168_pos = tgt_pos - 168
    feat["lag168_휴일여부"] = float(calc_calendar(timeline.index[lag168_pos])["is_hol"]) if lag168_pos >= 0 else np.nan

    for col in agg_df.columns:
        vals = agg_df[col].to_numpy(dtype=np.float64)
        l168 = vals[tgt_pos - 168] if tgt_pos >= 168 else np.nan
        l336 = vals[tgt_pos - 336] if tgt_pos >= 336 else np.nan
        l504 = vals[tgt_pos - 504] if tgt_pos >= 504 else np.nan
        feat[f"lag168_{col}"] = float(l168)
        feat[f"lag336_{col}"] = float(l336)
        feat[f"lag3w_med_{col}"] = safe_nanmedian_1d(np.array([l168, l336, l504]))

    for site in tr_cols:
        vals = timeline[site].to_numpy(dtype=np.float64)
        l168 = vals[tgt_pos - 168] if tgt_pos >= 168 else np.nan
        l336 = vals[tgt_pos - 336] if tgt_pos >= 336 else np.nan
        l504 = vals[tgt_pos - 504] if tgt_pos >= 504 else np.nan
        feat[f"lag168_{site}"] = float(l168)
        feat[f"lag3w_med_{site}"] = safe_nanmedian_1d(np.array([l168, l336, l504]))

        c0 = vals[orig_pos]
        c_lag = vals[orig_pos - 168] if orig_pos >= 168 else np.nan
        feat[f"cur_{site}"] = float(c0)
        feat[f"cur_{site}_vs_lag168"] = float(c0 - c_lag)

    for prefix, col in [("cur_in", "total_inflow"), ("cur_out", "total_outflow"), ("cur_net", "net_inflow")]:
        vals = agg_df[col].to_numpy(dtype=np.float64)
        c0 = vals[orig_pos]
        c1 = vals[orig_pos - 1] if orig_pos >= 1 else np.nan
        c2 = vals[orig_pos - 2] if orig_pos >= 2 else np.nan
        c3 = vals[orig_pos - 3] if orig_pos >= 3 else np.nan
        c_lag = vals[orig_pos - 168] if orig_pos >= 168 else np.nan
        feat[f"{prefix}_val"] = float(c0)
        feat[f"{prefix}_roll2_mean"] = safe_nanmean_1d(np.array([c0, c1]))
        feat[f"{prefix}_roll3_mean"] = safe_nanmean_1d(np.array([c0, c1, c2]))
        feat[f"{prefix}_roll3_med"] = safe_nanmedian_1d(np.array([c0, c1, c2]))
        feat[f"{prefix}_diff1"] = float(c0 - c1)
        feat[f"{prefix}_diff3"] = float(c0 - c3)
        feat[f"{prefix}_vs_lag168"] = float(c0 - c_lag)

    schema_key = "we" if is_weekend else "wd"
    schema_block = spec["feature_matrix_schema"][schema_key]
    ordered_cols: List[str] = schema_block["ordered_columns"]
    x_row = np.array([[feat.get(c, np.nan) for c in ordered_cols]], dtype=np.float64)
    return x_row, tgt_cal["bt"], tgt_cal["is_hol"], tgt_cal["op_hr"]


def run_experiment() -> None:
    station_key = os.getenv("TARGET_STATION", "yeouido_line5").strip()
    horizon_max = int(os.getenv("HORIZON_HOURS", "6").strip())
    if station_key not in STATION_ARTIFACTS:
        raise ValueError(f"지원하지 않는 역입니다: {station_key}")
    if not (1 <= horizon_max <= 48):
        raise ValueError("horizon_hours는 1~48 사이여야 합니다.")

    meta = STATION_ARTIFACTS[station_key]
    with open(meta["spec"], "r", encoding="utf-8") as f:
        spec = json.load(f)
    bundle = joblib.load(meta["bundle"])

    models = bundle["models"]
    baseline_lookup = bundle["baseline_lookup"]

    timeline, notices = load_station_timeline(station_key, spec)
    orig_ts = timeline.index[-1]

    print("=" * 80)
    print(f"[예측 실험] 역: {meta['label']} | 기준시각(t0): {orig_ts} | 범위: +1h ~ +{horizon_max}h")
    print("=" * 80)
    for n in notices:
        print(" ", n)

    rows = []
    for h in range(1, horizon_max + 1):
        tgt_ts = orig_ts + timedelta(hours=h)
        if tgt_ts.hour in (1, 2, 3, 4):
            rows.append(
                {
                    "horizon": f"+{h}h",
                    "target_ts": tgt_ts.strftime("%Y-%m-%d %H:%M"),
                    "bucket": "미운행",
                    "route": "-",
                    "boarding_pred": 0.0,
                    "alighting_pred": 0.0,
                }
            )
            continue

        bucket = select_bucket_name(spec, h)
        is_we_probe = calc_is_weekend_only(tgt_ts, spec)
        x_row, bt, hol, op_hr = build_feature_row(
            timeline=timeline,
            spec=spec,
            orig_ts=orig_ts,
            tgt_ts=tgt_ts,
            h=h,
            is_weekend=bool(hol == 1),
            has_wind=meta["has_wind"],
        )

        route = "we" if hol == 1 else "wd"
        base_b, base_a = get_baseline_pair(baseline_lookup, bt, hol, op_hr)
        res_b = float(models[bucket][f"{route}_b"].predict(x_row)[0])
        res_a = float(models[bucket][f"{route}_a"].predict(x_row)[0])

        rows.append(
            {
                "horizon": f"+{h}h",
                "target_ts": tgt_ts.strftime("%Y-%m-%d %H:%M"),
                "bucket": bucket,
                "route": route,
                "boarding_pred": round(max(0.0, base_b + res_b), 1),
                "alighting_pred": round(max(0.0, base_a + res_a), 1),
            }
        )

    out_df = pd.DataFrame(rows)
    print("\n" + out_df.to_markdown(index=False))


def calc_is_weekend_only(ts: pd.Timestamp, spec: dict) -> bool:
    biz = (ts - timedelta(days=1)).normalize() if ts.hour == 0 else ts.normalize()
    holidays = set(spec["calendar_and_holiday_rules"]["kr_holidays"])
    return bool(biz.dayofweek in (5, 6) or biz.strftime("%Y-%m-%d") in holidays)


if __name__ == "__main__":
    run_experiment()