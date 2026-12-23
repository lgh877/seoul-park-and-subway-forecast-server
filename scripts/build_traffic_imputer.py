import glob
import os
from pathlib import Path
from typing import Set

import joblib
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
TRAFFIC_XLSX_GLOB = str(BASE_DIR / "Data" / "traffic" / "*.xlsx")
OUTPUT_IMPUTER_PATH = BASE_DIR / "models" / "traffic_fallback_imputer.joblib"

YEOUIDO_SPOTS = ["C-06", "C-07", "C-08", "D-28", "D-41"]
YEOUIDO_TRAFFIC_COLS = [
    "C-06_유입", "C-07_유입", "C-08_유입", "D-28_유입", "D-41_유입",
    "C-06_유출", "C-08_유출", "D-28_유출", "D-41_유출",
]

KR_HOLIDAYS = {
    "2023-01-01", "2023-01-21", "2023-01-22", "2023-01-23", "2023-01-24",
    "2023-03-01", "2023-05-01", "2023-05-05", "2023-05-27", "2023-05-29",
    "2023-06-06", "2023-08-15", "2023-09-28", "2023-09-29", "2023-09-30",
    "2023-10-02", "2023-10-03", "2023-10-09", "2023-12-25",
    "2024-01-01", "2024-02-09", "2024-02-10", "2024-02-11", "2024-02-12",
    "2024-03-01", "2024-04-10", "2024-05-01", "2024-05-05", "2024-05-06",
    "2024-05-15", "2024-06-06", "2024-08-15", "2024-09-16", "2024-09-17",
    "2024-09-18", "2024-10-01", "2024-10-03", "2024-10-09", "2024-12-25",
    "2025-01-01", "2025-01-27", "2025-01-28", "2025-01-29", "2025-01-30",
    "2025-03-01", "2025-03-03", "2025-05-01", "2025-05-05", "2025-05-06",
    "2025-06-03", "2025-06-06", "2025-08-15", "2025-10-03", "2025-10-05",
    "2025-10-06", "2025-10-07", "2025-10-08", "2025-10-09", "2025-12-25",
    "2026-01-01", "2026-02-16", "2026-02-17", "2026-02-18", "2026-03-01",
    "2026-03-02", "2026-05-01", "2026-05-05", "2026-05-24", "2026-05-25",
    "2026-06-03", "2026-06-06", "2026-08-15", "2026-08-17", "2026-09-24",
    "2026-09-25", "2026-09-26", "2026-10-03", "2026-10-05", "2026-10-09",
    "2026-12-25",
}

KR_MYEONGJEOL = {
    "2023-01-01", "2023-01-21", "2023-01-22", "2023-01-23", "2023-01-24",
    "2023-09-28", "2023-09-29", "2023-09-30",
    "2024-01-01", "2024-02-09", "2024-02-10", "2024-02-11", "2024-02-12",
    "2024-09-16", "2024-09-17", "2024-09-18",
    "2025-01-01", "2025-01-27", "2025-01-28", "2025-01-29", "2025-01-30",
    "2025-10-05", "2025-10-06", "2025-10-07", "2025-10-08",
    "2026-01-01", "2026-02-16", "2026-02-17", "2026-02-18",
    "2026-09-24", "2026-09-25", "2026-09-26",
}

RALLY_DATES = set(pd.date_range("2024-12-03", "2025-04-06").strftime("%Y-%m-%d"))
MANUAL_EXCLUDE_DATES = {
    "2024-03-01", "2024-03-30", "2024-03-31", "2024-04-06", "2024-04-07",
    "2024-04-28", "2024-05-10", "2024-05-25", "2024-06-01", "2024-09-29",
    "2024-10-03", "2024-10-05", "2024-10-09", "2024-10-27", "2024-11-03",
    "2025-03-01", "2025-04-27", "2025-05-17", "2025-05-18", "2025-05-25",
    "2025-05-31", "2025-09-20", "2025-09-21", "2025-09-27", "2025-09-28",
    "2025-10-11", "2025-10-26", "2025-11-01", "2025-11-02", "2025-11-15",
    "2025-11-30", "2025-12-03",
    "2026-01-31", "2026-03-28", "2026-04-04", "2026-04-05", "2026-04-18",
    "2026-04-26", "2026-05-03", "2026-05-30", "2026-05-31", "2026-06-21",
    "2026-06-28", "2026-09-05", "2026-09-12", "2026-10-04", "2026-10-05",
    "2026-10-17", "2026-10-24", "2026-11-01", "2026-11-07", "2026-11-21",
}
EXCLUDE_DATES = RALLY_DATES | MANUAL_EXCLUDE_DATES


def classify_day_type(ts: pd.Timestamp, kr_holidays: Set[str], kr_myeongjeol: Set[str]) -> str:
    ymd = ts.strftime("%Y-%m-%d")
    if ymd in kr_myeongjeol:
        return "명절"
    if ts.dayofweek >= 5 or ymd in kr_holidays:
        return "주말"
    return "평일"


def load_yeouido_excel_history(xlsx_glob: str) -> pd.DataFrame:
    file_paths = sorted(glob.glob(xlsx_glob))
    if not file_paths:
        raise FileNotFoundError(f"엑셀 파일을 찾을 수 없습니다: {xlsx_glob}")

    df_list = []
    for file in file_paths:
        if os.path.basename(file).startswith("~$"):
            continue
        temp = pd.read_excel(file, sheet_name=1)
        temp.drop(columns=["지점명", "구분", "요일(2)"], errors="ignore", inplace=True)
        temp = temp[temp["지점번호"].isin(YEOUIDO_SPOTS)].copy()
        if not temp.empty:
            df_list.append(temp)

    raw = pd.concat(df_list, ignore_index=True)
    raw.columns = [str(c).replace("시", "") if str(c).endswith("시") else str(c) for c in raw.columns]

    hour_cols = [str(h) for h in range(24) if str(h) in raw.columns]
    long_df = raw.melt(
        id_vars=["일자", "지점번호", "방향"],
        value_vars=hour_cols,
        var_name="시",
        value_name="교통량",
    )
    long_df["교통량"] = pd.to_numeric(long_df["교통량"], errors="coerce")
    long_df = long_df.dropna(subset=["교통량"]).copy()

    date_str = long_df["일자"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    long_df["timestamp"] = pd.to_datetime(date_str, format="%Y%m%d") + pd.to_timedelta(
        long_df["시"].astype(int), unit="h"
    )
    long_df["컬럼"] = long_df["지점번호"].astype(str).str.strip() + "_" + long_df["방향"].astype(str).str.strip()
    long_df = long_df[long_df["컬럼"].isin(YEOUIDO_TRAFFIC_COLS)]

    pivoted = long_df.pivot_table(
        index="timestamp",
        columns="컬럼",
        values="교통량",
        aggfunc="mean",
    ).sort_index()
    pivoted.columns.name = None
    return pivoted[YEOUIDO_TRAFFIC_COLS]


def build_and_save_yeouido_imputer(hist_df: pd.DataFrame, save_path: Path) -> dict:
    ymd_s = pd.Series(hist_df.index.strftime("%Y-%m-%d"), index=hist_df.index)
    df = hist_df.loc[~ymd_s.isin(EXCLUDE_DATES)].copy()

    df["_month"] = df.index.month
    df["_hour"] = df.index.hour
    df["_day_type"] = [classify_day_type(ts, KR_HOLIDAYS, KR_MYEONGJEOL) for ts in df.index]

    payload = {
        "station": "여의도 [5·9호선]",
        "spots": YEOUIDO_SPOTS,
        "columns": YEOUIDO_TRAFFIC_COLS,
        "kr_holidays": sorted(KR_HOLIDAYS),
        "kr_myeongjeol": sorted(KR_MYEONGJEOL),
        "lookup_m_d_h": df.groupby(["_month", "_day_type", "_hour"])[YEOUIDO_TRAFFIC_COLS].median().to_dict(orient="index"),
        "lookup_d_h": df.groupby(["_day_type", "_hour"])[YEOUIDO_TRAFFIC_COLS].median().to_dict(orient="index"),
        "lookup_h": df.groupby("_hour")[YEOUIDO_TRAFFIC_COLS].median().to_dict(orient="index"),
        "global_median": df[YEOUIDO_TRAFFIC_COLS].median().to_dict(),
    }

    save_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(payload, save_path)
    return payload


if __name__ == "__main__":
    print("1) 여의도역 원본 엑셀 교통량 로드 중...")
    hist_df = load_yeouido_excel_history(TRAFFIC_XLSX_GLOB)
    print(f"   로드 범위: {hist_df.index.min()} ~ {hist_df.index.max()} | 총 {len(hist_df):,}시간")

    build_and_save_yeouido_imputer(hist_df, OUTPUT_IMPUTER_PATH)
    print(f"2) 여의도역 결측 보정 모델 저장 완료: {OUTPUT_IMPUTER_PATH}")