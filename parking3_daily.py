"""여의도 3주차장의 하루 이용대수(그날 들어온 차량 수) 예측.

1. 계절·달력 모델: 날짜만 보고 평소 이용대수를 예측(계절, 요일, 공휴일, 연휴, 최근·작년 이용 수준)
2. 기온별 날씨 모델: 1번 예측에 날씨에 따른 증감 비율을 곱함. 낮 최고기온 구간마다 따로 학습

    python 모델.py evaluate     # 매달 1일 이전 자료로만 다시 학습하며 2024~2026년 검증
    python 모델.py train        # 전체 자료로 학습해 저장
    python 모델.py predict      # Open-Meteo 예보를 새로 받아 앞으로 7일 예측

하루 이용대수는 주차가능대수와 다른 값입니다. 최근 수준은 이틀 전까지의 이용대수만 씁니다.
"""
from pathlib import Path
from functools import cache

import joblib
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA, MODEL = HERE / "models", HERE / "models/parking3_daily.joblib"
CLOSED = 150      # 이보다 적은 날은 침수·통제로 보고 학습과 채점에서 뺍니다.
LAG = 2           # 이용대수가 확인되기까지 걸리는 날수
CUTS = [0, 5, 10, 20, 28]
BANDS = ["0°C 미만", "0~5°C", "5~10°C", "10~20°C", "20~28°C", "28°C 이상"]
MIN_DAYS = 60     # 구간 자료가 이보다 적으면 나누지 않은 날씨 모델을 씁니다.

# 관공서 공휴일(대체·임시·선거일 포함). 5/1은 2025년까지 민간 휴무일, 2026년부터 공휴일입니다. 7/17은 2026년부터입니다.
HOLIDAYS = {
    2020: "0101 0124 0125 0126 0127 0301 0415 0430 0501 0505 0606 0815 0817 0930 1001 1002 1003 1009 1225",
    2021: "0101 0211 0212 0213 0301 0501 0505 0519 0606 0815 0816 0920 0921 0922 1003 1004 1009 1011 1225",
    2022: "0101 0131 0201 0202 0301 0309 0501 0505 0508 0601 0606 0815 0909 0910 0911 0912 1003 1009 1010 1225",
    2023: "0101 0121 0122 0123 0124 0301 0501 0505 0527 0529 0606 0815 0928 0929 0930 1002 1003 1009 1225",
    2024: "0101 0209 0210 0211 0212 0301 0410 0501 0505 0506 0515 0606 0815 0916 0917 0918 1001 1003 1009 1225",
    2025: "0101 0127 0128 0129 0130 0301 0303 0501 0505 0506 0603 0606 0815 1003 1005 1006 1007 1008 1009 1225",
    2026: "0101 0216 0217 0218 0301 0302 0501 0505 0524 0525 0603 0606 0717 0815 0817 0924 0925 0926 1003 1005 1009 1225",
    2027: "0101"}
HOLIDAY = pd.DatetimeIndex([pd.Timestamp(f"{y}{d}") for y, s in HOLIDAYS.items() for d in s.split()])

CALENDAR = [f"요일{k}" for k in range(7)] + ["공휴일", "쉬는날", "전날쉼", "다음날쉼", "연휴길이", "계절sin", "계절cos",
                                          "봄", "여름", "가을", "겨울", "연도", "최근같은유형", "최근4주", "작년같은때"]
WEATHER = ["낮최고", "평소대비기온", "낮강수", "낮눈", "강수시간", "낮풍속", "쉬는날"]


def usage():
    d = pd.read_csv(DATA / "parking3_daily_usage.csv", encoding="utf-8", dtype={"주차대수": float})
    s = d.set_index(pd.to_datetime(d["날짜"]))["주차대수"].sort_index()
    return s.where(s >= CLOSED).asfreq("D")


def daily_weather(hourly, suffix=""):
    """09~18시의 날씨. 강수·눈은 직전 1시간의 합이라 10~18시 값이 09~18시에 해당합니다."""
    h = pd.DataFrame(hourly)
    h = h.set_index(pd.to_datetime(h.pop("time"))).rename(columns=lambda c: c.removesuffix(suffix))
    g = lambda c, a: h[c].between_time(a, "18:00").groupby(lambda t: t.normalize())
    w = pd.DataFrame({"낮최고": g("temperature_2m", "09:00").max(), "낮강수": g("precipitation", "10:00").sum(),
                         "낮눈": g("snowfall", "10:00").sum(), "낮풍속": g("wind_speed_10m", "09:00").mean(),
                         "강수시간": g("precipitation", "10:00").agg(lambda v: (v >= .5).sum())})
    return w.assign(쉬는날=((w.index.dayofweek >= 5) | w.index.isin(HOLIDAY)).astype(float))


def read(name):
    return json.loads((DATA / f"{name}.json").read_text())["hourly"]


def calendar(days, used, special=()):
    """날짜와 (LAG일 전까지의) 이용대수만으로 만든 특성."""
    holiday = HOLIDAY.union(pd.DatetimeIndex(list(special)))
    days, off = pd.DatetimeIndex(days), lambda t: (t.dayofweek >= 5) | t.isin(holiday)
    one = pd.Timedelta(days=1)
    x = pd.DataFrame({f"요일{k}": (days.dayofweek == k).astype(float) for k in range(7)}, index=days)
    x["공휴일"], x["쉬는날"] = days.isin(holiday).astype(float), off(days).astype(float)
    x["전날쉼"], x["다음날쉼"] = off(days - one).astype(float), off(days + one).astype(float)
    wide = pd.date_range(days.min() - 15 * one, days.max() + 15 * one)
    o = pd.Series(off(wide), wide)
    x["연휴길이"] = o.groupby((o != o.shift()).cumsum()).transform("sum").reindex(days).to_numpy(float)
    angle = 2 * np.pi * days.dayofyear / 365.25
    x["계절sin"], x["계절cos"], x["연도"] = np.sin(angle), np.cos(angle), days.year + days.dayofyear / 366
    for name, months in (("봄", (3, 4, 5)), ("여름", (6, 7, 8)), ("가을", (9, 10, 11)), ("겨울", (12, 1, 2))):
        x[name] = days.month.isin(months).astype(float)
    seen = used.dropna()
    kind = lambda t: np.select([off(t) & (t.dayofweek != 5), t.dayofweek == 5], [2, 1], 0)  # 일·공휴일 / 토 / 평일
    seen_kind, now_kind = kind(seen.index), kind(days)
    rows = []
    for d, k in zip(days, now_kind):
        ok = seen.index <= d - LAG * one
        same = seen[ok & (seen_kind == k)]
        year = d - pd.Timedelta(days=364)
        near = same[abs((same.index - year).days) <= 14]
        rows.append((same.iloc[-4:].median(), seen[ok & (seen.index > d - 30 * one)].median(), near.median()))
    x[["최근같은유형", "최근4주", "작년같은때"]] = rows
    return x



@cache
def saved():
    import hashlib
    if hashlib.sha256(MODEL.read_bytes()).hexdigest() != '0bde99e7a1bc6be8d92baea5bde6566b1e6fb550fa82098b6903582e5be2a466':
        raise ValueError('daily model hash mismatch')
    return joblib.load(MODEL)


def expected(day, weather, special):
    raw = pd.DataFrame(weather).set_index(pd.to_datetime(weather["time"]))
    day = pd.Timestamp(day).normalize()
    for col, start in [("temperature_2m",9),("wind_speed_10m",9),("precipitation",10),("snowfall",10)]:
        needed = pd.date_range(day+pd.Timedelta(hours=start),day+pd.Timedelta(hours=18),freq="h")
        if raw[col].reindex(needed).isna().any():
            raise ValueError("daily weather incomplete")
    w = daily_weather(weather)
    day = pd.Timestamp(day).normalize()
    past = w.loc[w.index < day, '낮최고'].tail(30)
    if len(past) != 30 or past.isna().any():
        raise ValueError('daily weather history missing')
    row = w.loc[[day]].assign(평소대비기온=lambda q: q['낮최고']-past.mean(), 쉬는날=1.)
    if not np.isfinite(row[WEATHER].to_numpy()).all():
        raise ValueError('daily weather missing')
    s = saved()
    base = np.exp(s['calendar'].predict(calendar([day], usage(), special)[CALENDAR].fillna(-1)))
    return float((base * np.exp(s['weather']['전체'].predict(row[WEATHER])))[0])
