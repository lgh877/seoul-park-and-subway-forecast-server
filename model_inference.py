"""Feature generation and inference for the exported subway residual models."""

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

MODEL_DIR = Path(__file__).resolve().parent / "models"
STATION_GROUPS = {
    "yeouido_line5": "yeouido",
    "yeouido_line9": "yeouido",
    "gangnam_shinbundang": "gangnam",
}
EARLY_HOURS = (1, 2, 3, 4, 5)
DAYTIME_HOURS = (11, 12, 13, 14, 15, 16)
WEATHER_PATH_COLUMNS = {
    "기온(°C)": "delta_temp",
    "강수량(mm)": "delta_rain",
    "습도(%)": "delta_hum",
    "풍속(m/s)": "delta_wind",
}


@dataclass(frozen=True)
class ForecastModel:
    spec: dict
    feature_columns: dict[str, list[str]]
    models: dict
    baseline: dict


@dataclass(frozen=True)
class ForecastInputs:
    # Time indexes are KST wall-clock hours, with no timezone attached.
    origin: pd.Timestamp
    traffic: pd.DataFrame
    raw_weather: pd.DataFrame
    weather: pd.DataFrame
    notices: list[str]


@cache
def load_forecast_spec(station: str) -> dict:
    if station not in STATION_GROUPS:
        raise ValueError(f"지원하지 않는 역입니다: {station}")
    path = MODEL_DIR / f"{station}_traffic_residual_spec2.json"
    with path.open(encoding="utf-8") as file:
        return json.load(file)


@cache
def load_forecast_model(station: str) -> ForecastModel:
    spec = load_forecast_spec(station)
    bundle = joblib.load(MODEL_DIR / spec["artifact_files"]["model_bundle"])
    if bundle["spec_version"] != spec["spec_version"]:
        raise ValueError(f"{station}: 모델 번들과 명세 버전이 다릅니다.")

    architecture = spec["baseline_and_residual_architecture"]
    buckets = architecture["horizon_buckets"]
    bucket_ranges = tuple((b["name"], b["h_min"], b["h_max"], b["train_samples_per_row"]) for b in buckets)
    intervals = [h for _, first, last, _ in bucket_ranges for h in range(first, last + 1)]
    if (
        set(bundle["models"]) != {name for name, *_ in bucket_ranges}
        or bucket_ranges != tuple(bundle["horizon_buckets"])
        or sorted(intervals) != list(range(1, architecture["max_horizon"] + 1))
        or bundle["max_horizon"] != architecture["max_horizon"]
    ):
        raise ValueError(f"{station}: 모델의 예측 구간이 명세와 다릅니다.")

    feature_columns = {}
    for route in ("wd", "we"):
        blocks = [
            block for name, block in spec["feature_matrix_schema"].items()
            if name == route or name.startswith(f"{route} (")
        ]
        if len(blocks) != 1:
            raise ValueError(f"{station}: {route} 입력 스키마가 하나여야 합니다.")
        block = blocks[0]
        ordered = block["ordered_columns"]
        if (
            ordered != list(bundle[f"feature_cols_{route}"])
            or len(ordered) != block["n_features"]
            or len(set(ordered)) != len(ordered)
        ):
            raise ValueError(f"{station}: {route} 피처 이름 또는 순서가 명세와 다릅니다.")
        for name, models in bundle["models"].items():
            for target in ("b", "a"):
                if models[f"{route}_{target}"].n_features_in_ != len(ordered):
                    raise ValueError(f"{station}/{name}/{route}_{target}: 모델 입력 차원이 명세와 다릅니다.")
        feature_columns[route] = ordered

    return ForecastModel(
        spec=spec,
        feature_columns=feature_columns,
        models=bundle["models"],
        baseline=bundle[architecture["baseline_bundle_key"]],
    )


def business_dates(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    return (index - pd.Timedelta(hours=1)).normalize()


def traffic_history_hours(spec: dict) -> int:
    contract = spec["serving_input_contract"]["history_and_forecast_window"]
    rules = spec["timeline_and_missing_value_rules"]
    padding = rules["missing_value_imputation"]["traffic_columns"]["limit"]
    if rules["early_hours_compressed"]:
        # The first retained 05:00 aggregate can also need 01:00 through 04:00.
        padding += len(EARLY_HOURS) - 1
    return contract["past_traffic_lookback_hours"] + padding


def weather_window(
    origin: pd.Timestamp, horizon_hours: int, spec: dict
) -> tuple[pd.Timestamp, pd.Timestamp]:
    contract = spec["serving_input_contract"]["history_and_forecast_window"]
    rules = spec["timeline_and_missing_value_rules"]
    padding = pd.Timedelta(hours=rules["missing_value_imputation"]["weather_columns"]["limit"])
    start = origin - pd.Timedelta(hours=contract["past_weather_lookback_hours"])
    end = origin + pd.Timedelta(hours=contract["future_weather_horizon_hours"])
    last_target = origin + pd.Timedelta(hours=horizon_hours)
    if last_target.hour in rules["non_operating_calendar_hours"]:
        last_target = last_target.normalize()
    last_business_day_end = business_dates(pd.DatetimeIndex([last_target]))[0] + pd.Timedelta(days=1)
    return start - padding, max(end, last_business_day_end) + padding


def prepare_traffic(traffic: pd.DataFrame, origin: pd.Timestamp, spec: dict) -> pd.DataFrame:
    rules = spec["timeline_and_missing_value_rules"]
    imputation = rules["missing_value_imputation"]["traffic_columns"]
    start = origin - pd.Timedelta(hours=traffic_history_hours(spec))
    index = pd.date_range(start, origin, freq=rules["frequency"])
    hourly = traffic.reindex(index)[imputation["columns"]].astype("float64")
    if rules["early_hours_compressed"]:
        early = hourly.loc[index.hour.isin(EARLY_HOURS)]
        sums = early.groupby(early.index.normalize()).sum(min_count=len(EARLY_HOURS))
        sums.index += pd.Timedelta(hours=EARLY_HOURS[-1])
        hourly.loc[index.hour == EARLY_HOURS[-1]] = sums.reindex(index[index.hour == EARLY_HOURS[-1]])
        hourly.loc[index.hour.isin(EARLY_HOURS[:-1])] = np.nan
    return hourly.ffill(limit=imputation["limit"])


def prepare_weather(
    weather: pd.DataFrame, origin: pd.Timestamp, horizon_hours: int, spec: dict
) -> tuple[pd.DataFrame, pd.DataFrame]:
    rules = spec["timeline_and_missing_value_rules"]
    imputation = rules["missing_value_imputation"]["weather_columns"]
    start, end = weather_window(origin, horizon_hours, spec)
    index = pd.date_range(start, end, freq=rules["frequency"])
    raw = weather.reindex(index)[imputation["columns"]].astype("float64")
    if rules["early_hours_compressed"]:
        # The Yeouido training CSV contains weather only for operating hours.
        raw.loc[index.hour.isin(rules["non_operating_calendar_hours"])] = np.nan
    hourly = raw.interpolate(method="linear", limit=imputation["limit"])
    return raw, hourly


def calendar_features(index: pd.DatetimeIndex, spec: dict) -> pd.DataFrame:
    from calendar_utils import calendar_rules
    dates = business_dates(index)
    years = range((dates.min() - pd.Timedelta(days=7)).year, (dates.max() + pd.Timedelta(days=7)).year + 1)
    rules, _ = calendar_rules(years, spec["calendar_and_holiday_rules"])
    date_strings = dates.strftime("%Y-%m-%d")
    dow = dates.dayofweek.to_numpy()
    op_hours = np.where(index.hour == 0, 24, index.hour)
    holiday = date_strings.isin(rules["kr_holidays"])
    festival = date_strings.isin(rules["kr_myeongjeol"])
    festival_day = date_strings.isin(rules["kr_myeongjeol_dday"])
    festival_eve = date_strings.isin(rules["kr_myeongjeol_prev"])
    is_holiday = (dow >= 5) | holiday
    baseline_type = np.select(
        [festival_day, festival_eve, festival, holiday, dow == 6, dow == 5],
        [5, 4, 6, 3, 2, 1],
        default=0,
    )

    distinct_days = pd.date_range(dates.min() - pd.Timedelta(days=7), dates.max() + pd.Timedelta(days=7))
    contiguous_holiday = pd.Series(
        (distinct_days.dayofweek >= 5) | distinct_days.strftime("%Y-%m-%d").isin(rules["kr_holidays"]),
        index=distinct_days,
    )
    streak_groups = (~contiguous_holiday).cumsum()
    streak_length = contiguous_holiday.groupby(streak_groups).transform("sum").where(contiguous_holiday, 0)
    streak_day = contiguous_holiday.groupby(streak_groups).cumsum()
    previous_holiday = contiguous_holiday.shift(1).reindex(dates).to_numpy(dtype=bool)
    next_holiday = contiguous_holiday.shift(-1).reindex(dates).to_numpy(dtype=bool)
    return pd.DataFrame(
        {
            "운영시간": op_hours,
            "op_sin": np.sin(2 * np.pi * op_hours / 24.0),
            "op_cos": np.cos(2 * np.pi * op_hours / 24.0),
            "월": dates.month,
            "요일": dow,
            "doy_sin": np.sin(2 * np.pi * dates.dayofyear / 365.25),
            "doy_cos": np.cos(2 * np.pi * dates.dayofyear / 365.25),
            "휴일여부": is_holiday.astype(int),
            "휴일세부유형": baseline_type,
            "전날_휴일여부": previous_holiday.astype(int),
            "다음날_휴일여부": next_holiday.astype(int),
            "징검다리_평일여부": (~is_holiday & previous_holiday & next_holiday).astype(int),
            "명절여부": festival.astype(int),
            "명절_당일여부": festival_day.astype(int),
            "명절_전날여부": festival_eve.astype(int),
            "명절_다음날여부": date_strings.isin(rules["kr_myeongjeol_next"]).astype(int),
            "상권_휴무여부": date_strings.isin(rules["retail_closed_dates"]).astype(int),
            "연휴_총길이": streak_length.reindex(dates).to_numpy(),
            "연휴_경과일수": streak_day.reindex(dates).to_numpy(),
        },
        index=index,
    )


def weather_features(inputs: ForecastInputs, spec: dict) -> pd.DataFrame:
    raw, hourly = inputs.raw_weather, inputs.weather
    dates = business_dates(raw.index)
    aggregation = {
        "일평균기온": ("기온(°C)", "mean"),
        "일중앙기온": ("기온(°C)", "median"),
        "일최저기온": ("기온(°C)", "min"),
        "일최고기온": ("기온(°C)", "max"),
        "일누적강수량": ("강수량(mm)", "sum"),
        "일최대시간강수량": ("강수량(mm)", "max"),
        "일평균습도": ("습도(%)", "mean"),
        "일중앙습도": ("습도(%)", "median"),
    }
    if "풍속(m/s)" in raw:
        aggregation["일평균풍속"] = ("풍속(m/s)", "mean")
    daily = raw.groupby(dates).agg(**aggregation)
    daily["일교차"] = daily["일최고기온"] - daily["일최저기온"]
    daily["전일_누적강수량"] = daily["일누적강수량"].shift(freq="D").reindex(daily.index).fillna(0.0)
    noon = raw.index.hour.isin(DAYTIME_HOURS)
    noon_temp = raw.loc[noon, "기온(°C)"].groupby(dates[noon])
    daily["낮평균기온"] = noon_temp.mean()
    daily["낮중앙기온"] = noon_temp.median()
    daily["낮기온_회복폭"] = daily["낮평균기온"] - daily["일최저기온"]
    daily = daily.reindex(dates).set_axis(hourly.index)

    temp = hourly["기온(°C)"]
    rain = hourly["강수량(mm)"]
    humidity = hourly["습도(%)"]
    extra = {}
    for direction, sign in (("prev", 1), ("next", -1)):
        temps = pd.concat([temp.shift(sign * h) for h in (1, 2, 3)], axis=1)
        rains = pd.concat([rain.shift(sign * h) for h in (1, 2, 3)], axis=1)
        extra[f"temp_med_{direction}3"] = temps.median(axis=1)
        extra[f"rain_med_{direction}3"] = rains.median(axis=1)
        extra[f"rain_{direction}3_sum"] = rains.fillna(0.0).sum(axis=1)
        for offset in (3, 6):
            extra[f"temp_chg_{direction}{offset}"] = sign * (temp - temp.shift(sign * offset))

    rain_filled = rain.fillna(0.0)
    for length in (12, 24, 48):
        extra[f"rain_prev{length}_sum"] = rain_filled.rolling(length, min_periods=1).sum()

    threshold = spec["feature_engineering"]["flood_and_heavy_rain_features"]["thresholds"]
    extra["호우주의_여부"] = (
        (extra["rain_prev3_sum"] >= threshold["heavy_rain_3h_mm"])
        | (extra["rain_prev12_sum"] >= threshold["heavy_rain_12h_mm"])
        | (daily["일누적강수량"] >= threshold["heavy_rain_day_mm"])
    )
    extra["침수우려_여부"] = (
        (extra["rain_prev24_sum"] >= threshold["flood_risk_24h_mm"])
        | (extra["rain_prev48_sum"] >= threshold["flood_risk_48h_mm"])
        | (daily["일최대시간강수량"] >= threshold["flood_risk_1h_mm"])
    )
    extra["침수초과_강수량"] = (extra["rain_prev48_sum"] - threshold["flood_risk_24h_mm"]).clip(lower=0.0)
    mean_temp = daily["일평균기온"]
    extra["더위_여부"] = (mean_temp > 22.0).astype(float).where(mean_temp.notna())
    extra["더위_초과온도"] = (mean_temp - 22.0).clip(lower=0.0)
    extra["한파_여부"] = (mean_temp <= 0.0).astype(float).where(mean_temp.notna())
    extra["강수여부"] = (rain > 0.0).astype(float).where(rain.notna())
    extra["불쾌지수"] = 0.81 * temp + 0.01 * humidity * (0.99 * temp - 14.3) + 46.3
    extra["temp_vs_day_med"] = temp - daily["일중앙기온"]
    return pd.concat([hourly, daily, pd.DataFrame(extra, index=hourly.index)], axis=1)


def traffic_features(
    inputs: ForecastInputs, spec: dict, calendar: pd.DataFrame
) -> tuple[pd.DataFrame, dict[str, float]]:
    columns = spec["serving_input_contract"]["required_traffic_columns"]
    traffic = inputs.traffic.reindex(calendar.index)
    inflow = traffic[columns["inflow_cols"]].sum(axis=1, min_count=1)
    outflow = traffic[columns["outflow_cols"]].sum(axis=1, min_count=1)
    total = inflow + outflow
    aggregates = {
        "total_inflow": inflow,
        "total_outflow": outflow,
        "total_traffic": total,
        "net_inflow": inflow - outflow,
        "inflow_ratio": inflow / total.clip(lower=1.0),
    }
    lags = {"lag168_휴일여부": calendar["휴일여부"].shift(168)}
    for name, series in {**aggregates, **dict(traffic.items())}.items():
        weeks = [series.shift(hours) for hours in (168, 336, 504)]
        lags[f"lag168_{name}"] = weeks[0]
        if name in aggregates:
            lags[f"lag336_{name}"] = weeks[1]
        lags[f"lag3w_med_{name}"] = pd.concat(weeks, axis=1).median(axis=1)

    origin = inputs.origin
    context = {
        "orig_휴일여부": calendar.at[origin, "휴일여부"],
        "orig_기준선유형": calendar.at[origin, "휴일세부유형"],
    }
    for prefix, name in (("cur_in", "total_inflow"), ("cur_out", "total_outflow"), ("cur_net", "net_inflow")):
        series = aggregates[name]
        now_val = series.at[origin]
        last_three = series.loc[origin - pd.Timedelta(hours=2) : origin]
        context.update(
            {
                f"{prefix}_val": now_val,
                f"{prefix}_roll2_mean": last_three.iloc[-2:].mean(),
                f"{prefix}_roll3_mean": last_three.mean(),
                f"{prefix}_roll3_med": last_three.median(),
                f"{prefix}_diff1": now_val - series.at[origin - pd.Timedelta(hours=1)],
                f"{prefix}_diff3": now_val - series.at[origin - pd.Timedelta(hours=3)],
                f"{prefix}_vs_lag168": now_val - lags[f"lag168_{name}"].at[origin],
            }
        )
    for name, series in traffic.items():
        now_val = series.at[origin]
        context[f"cur_{name}"] = now_val
        context[f"cur_{name}_vs_lag168"] = now_val - lags[f"lag168_{name}"].at[origin]

    return pd.DataFrame(lags, index=calendar.index), context


def build_feature_rows(
    inputs: ForecastInputs, spec: dict, targets: pd.DatetimeIndex
) -> pd.DataFrame:
    origin = inputs.origin
    index = pd.date_range(inputs.traffic.index[0], inputs.weather.index[-1], freq="h")
    hourly = inputs.weather
    start = hourly.index.get_loc(origin)
    target_positions = hourly.index.get_indexer(targets)
    if (target_positions <= start).any():
        raise ValueError("목표 시각은 기준 시각 이후의 기상 시간축에 있어야 합니다.")
    ends = target_positions + 1
    calendar = calendar_features(index, spec)
    lags, context = traffic_features(inputs, spec, calendar)
    weather = weather_features(inputs, spec)
    temp = hourly["기온(°C)"].to_numpy()
    rain = hourly["강수량(mm)"].to_numpy()
    # Match the notebook's prefix-sum differences on the available hourly grid.
    temp_sum = np.r_[0.0, np.cumsum(np.nan_to_num(temp, nan=0.0))]
    temp_count = np.r_[0, np.cumsum(~np.isnan(temp))]
    rain_sum = np.r_[0.0, np.cumsum(np.nan_to_num(rain, nan=0.0))]
    path_count = temp_count[ends] - temp_count[start]
    path_temp = np.divide(
        temp_sum[ends] - temp_sum[start],
        path_count,
        out=np.full(len(targets), np.nan),
        where=path_count > 0,
    )
    path_deltas = hourly.loc[targets].subtract(hourly.loc[origin]).rename(columns=WEATHER_PATH_COLUMNS)
    path_deltas["path_temp_mean"] = path_temp
    path_deltas["path_rain_sum"] = rain_sum[ends] - rain_sum[start]
    return pd.concat(
        [
            calendar.loc[targets],
            weather.loc[targets],
            lags.loc[targets],
            pd.DataFrame(context, index=targets),
            pd.Series(((targets - origin) / pd.Timedelta(hours=1)).astype(float), index=targets, name="horizon_h"),
            path_deltas,
        ],
        axis=1,
    )


def baseline_values(lookup: dict, target_rows: pd.DataFrame, suffix: str) -> np.ndarray:
    by_type = lookup[f"bt_hr_{suffix}"]
    by_holiday = lookup[f"hol_hr_{suffix}"]
    by_hour = lookup[f"hr_{suffix}"]
    return np.array(
        [
            by_type.get((kind, hour), by_holiday.get((holiday, hour), by_hour.get(hour, 0.0)))
            for kind, holiday, hour in target_rows[["휴일세부유형", "휴일여부", "운영시간"]].itertuples(index=False, name=None)
        ],
        dtype=np.float64,
    )


def predict_forecast(model: ForecastModel, inputs: ForecastInputs, horizon_hours: int) -> pd.DataFrame:
    architecture = model.spec["baseline_and_residual_architecture"]
    if not 1 <= horizon_hours <= architecture["max_horizon"]:
        raise ValueError(f"예측 범위는 1~{architecture['max_horizon']}시간입니다.")

    targets = pd.date_range(inputs.origin + pd.Timedelta(hours=1), periods=horizon_hours, freq="h")
    closed_hours = model.spec["timeline_and_missing_value_rules"]["non_operating_calendar_hours"]
    operating = targets[~targets.hour.isin(closed_hours)]
    result = pd.DataFrame(
        {
            "horizon": [f"+{hour}h" for hour in range(1, horizon_hours + 1)],
            "bucket": "미운행",
            "route": "-",
            "boarding_pred": 0.0,
            "alighting_pred": 0.0,
        },
        index=targets,
    )
    if operating.empty:
        return result

    features = build_feature_rows(inputs, model.spec, operating)
    for bucket in architecture["horizon_buckets"]:
        in_bucket = features["horizon_h"].between(bucket["h_min"], bucket["h_max"])
        for route, holiday_flag in (("wd", 0), ("we", 1)):
            rows = features.loc[in_bucket & (features["휴일여부"] == holiday_flag)]
            if rows.empty:
                continue
            matrix = rows[model.feature_columns[route]].to_numpy(dtype=np.float64)
            models = model.models[bucket["name"]]
            result.loc[rows.index, "bucket"] = bucket["name"]
            result.loc[rows.index, "route"] = route
            for suffix, name in (("b", "boarding_pred"), ("a", "alighting_pred")):
                residual = models[f"{route}_{suffix}"].predict(matrix)
                total = baseline_values(model.baseline, rows, suffix) + residual
                result.loc[rows.index, name] = np.maximum(0.0, total)

    return result
