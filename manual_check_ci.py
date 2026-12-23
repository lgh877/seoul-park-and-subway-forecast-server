import os
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from main import (
    IMPUTERS,
    KST,
    LOOKBACK_TRAFFIC_HOURS,
    STATION_CONFIG,
    FallbackImputerWrapper,
    get_latest_available_traffic_hour,
    now_kst,
    get_supabase,
    to_kst_iso,
)

RUN_MODE = os.getenv("RUN_MODE", "check").strip().lower()


def fetch_raw_traffic_df(station_group: str):
    cfg = STATION_CONFIG[station_group]
    t_latest = get_latest_available_traffic_hour()
    t_start = t_latest - timedelta(hours=LOOKBACK_TRAFFIC_HOURS)

    res = (
        get_supabase().table(cfg["traffic_table"])
        .select("*")
        .gte("ts", to_kst_iso(t_start))
        .lte("ts", to_kst_iso(t_latest))
        .order("ts")
        .execute()
    )
    df = pd.DataFrame(res.data or [])
    if df.empty:
        return df, (t_start, t_latest)

    df["ts"] = pd.to_datetime(df["ts"], utc=True).dt.tz_convert(KST)
    df = df.set_index("ts").sort_index()
    return df, (t_start, t_latest)


def check_and_optionally_apply(station_group: str, apply_changes: bool) -> None:
    cfg = STATION_CONFIG[station_group]
    df, (t_start, t_latest) = fetch_raw_traffic_df(station_group)
    db_cols = list(cfg["db_to_model_col"].keys())

    print("\n" + "=" * 68)
    print(f"[{cfg['label']}] 테이블: {cfg['traffic_table']} | 모드: {RUN_MODE}")
    print(f"조회 구간: {t_start.strftime('%Y-%m-%d %H:%M')} ~ {t_latest.strftime('%Y-%m-%d %H:%M')} (KST)")

    if df.empty:
        print("  ⚠️ 데이터가 비어 있습니다.")
        return

    df[db_cols] = df[db_cols].apply(pd.to_numeric, errors="raise").astype(float)
    null_counts = df[db_cols].isna().sum()
    zero_counts = (df[db_cols] <= 0).sum()

    print(f"적재된 행 수: {len(df)} / {LOOKBACK_TRAFFIC_HOURS + 1}시간")
    print(f"{'컬럼명':<12} {'모델컬럼':<12} {'NULL(결측)':>12} {'0 이하(이상치)':>14}")
    print("-" * 68)
    for db_col in db_cols:
        print(
            f"{db_col:<12} {cfg['db_to_model_col'][db_col]:<12} "
            f"{int(null_counts[db_col]):>12} {int(zero_counts[db_col]):>14}"
        )

    bad_mask = df[db_cols].isna().any(axis=1) | (df[db_cols] <= 0).any(axis=1)
    bad_rows = df.loc[bad_mask]
    if bad_rows.empty:
        print("\n  ✅ NULL 및 0 이하 이상치가 없습니다.")
        return

    print(f"\n  -> 이상치/결측 포함 시각 총 {len(bad_rows)}시간 (최근 최대 5건):")
    for ts in bad_rows.index[-5:]:
        items = []
        for c in db_cols:
            v = bad_rows.at[ts, c]
            if pd.isna(v):
                items.append(f"{c}=NULL")
            elif v <= 0:
                items.append(f"{c}={v}")
        print(f"     · {ts.strftime('%Y-%m-%d %H:%M')} : {', '.join(items)}")

    if not apply_changes:
        print("\n  [check 모드] 현황 점검만 수행했으며 DB는 수정하지 않았습니다.")
        return

    # apply 모드: 0 이하 -> NaN 치환 -> ffill(4h) -> 평상시 중앙값 추이 대체
    if station_group not in IMPUTERS:
        IMPUTERS[station_group] = FallbackImputerWrapper(Path(cfg["imputer_path"]))
    imputer = IMPUTERS[station_group]

    work = df[db_cols].copy().mask(df[db_cols] <= 0, np.nan)
    bad_before = work.isna()
    # 누락된 행도 경과 시간에 포함하고 기존 DB 행만 수정합니다.
    work = work.asfreq("h").ffill(limit=4).loc[df.index]

    for db_col in db_cols:
        model_col = cfg["db_to_model_col"][db_col]
        na_times = work.index[work[db_col].isna()]
        if len(na_times) > 0 and imputer.available:
            for ts in na_times:
                val = imputer.get_value(ts.tz_localize(None), model_col)
                if pd.notna(val):
                    work.at[ts, db_col] = float(val)

    unresolved = bad_before & (~np.isfinite(work) | (work <= 0))
    if unresolved.any().any():
        raise ValueError(f"{station_group}: 보정 불가 {int(unresolved.sum().sum())}건, 해당 테이블 저장 중단")

    now_iso = to_kst_iso(now_kst())
    records = []
    for ts in work.index[bad_before.any(axis=1)]:
        row = {"ts": to_kst_iso(ts.to_pydatetime()), "fetched_at": now_iso}
        for c in db_cols:
            v = work.at[ts, c]
            row[c] = float(round(v, 1)) if bad_before.at[ts, c] else float(v)
        records.append(row)

    for i in range(0, len(records), 50):
        get_supabase().table(cfg["traffic_table"]).upsert(records[i : i + 50], on_conflict="ts").execute()

    print(f"\n  ✅ [apply 모드] 총 {len(records)}개 시각의 보정값을 Supabase에 반영했습니다.")


if __name__ == "__main__":
    apply_flag = RUN_MODE == "apply"
    for group in STATION_CONFIG:
        check_and_optionally_apply(group, apply_changes=apply_flag)
