import contextlib
import io
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

import main
from model_inference import (
    ForecastInputs,
    build_feature_rows,
    load_forecast_model,
    load_forecast_spec,
    predict_forecast,
    prepare_traffic,
    prepare_weather,
)
from test_predict_workflow import run_experiment


STATIONS = ("yeouido_line5", "yeouido_line9", "gangnam_shinbundang")


def source_data(origin: pd.Timestamp, spec: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    contract = spec["serving_input_contract"]
    times = pd.date_range(origin - pd.Timedelta(days=22), origin + pd.Timedelta(days=4), freq="h")
    traffic = pd.DataFrame(
        {name: 100.0 + times.hour for name in contract["required_traffic_columns"]["all_traffic_cols"]},
        index=times,
    )
    weather = pd.DataFrame(
        {
            "기온(°C)": times.hour.astype(float),
            "강수량(mm)": 0.0,
            "습도(%)": 70.0,
            "풍속(m/s)": 5.0,
        },
        index=times,
    )
    return traffic, weather[contract["required_weather_columns"]]


def feature_inputs(origin, spec, traffic, weather, horizon_hours=48):
    raw, hourly = prepare_weather(weather, origin, horizon_hours, spec)
    return ForecastInputs(origin, prepare_traffic(traffic, origin, spec), raw, hourly, [])


def table_rows(frame, column_mapping):
    records = frame.rename(columns={value: key for key, value in column_mapping.items()}).copy()
    records["ts"] = [main.to_kst_iso(ts) for ts in frame.index]
    records = records.astype(object).where(records.notna(), None)
    return records.to_dict(orient="records")


class ReadQuery:
    def __init__(self, records):
        self.records = records
        self.columns = []

    def select(self, names):
        self.columns = names.split(",")
        return self

    def eq(self, name, value):
        self.records = [row for row in self.records if row.get(name) == value]
        return self

    def gte(self, name, value):
        self.records = [row for row in self.records if row[name] >= value]
        return self

    def lte(self, name, value):
        self.records = [row for row in self.records if row[name] <= value]
        return self

    def order(self, name):
        self.records = sorted(self.records, key=lambda row: row[name])
        return self

    def execute(self):
        return SimpleNamespace(data=[{col: row[col] for col in self.columns} for row in self.records])


class ForecastTests(unittest.TestCase):
    def test_traffic_aggregation_and_short_gap_rules(self):
        origin = pd.Timestamp("2025-07-26 05:00")
        for station in STATIONS:
            with self.subTest(station=station):
                spec = load_forecast_spec(station)
                traffic, _ = source_data(origin, spec)
                missing, regular, zero_col = traffic.columns[:3]
                traffic.at[origin - pd.Timedelta(hours=1), missing] = np.nan
                traffic.loc[origin - pd.Timedelta(hours=4):origin, zero_col] = 0.0
                hourly = prepare_traffic(traffic, origin, spec)

                self.assertEqual(hourly.index[-1], origin)
                self.assertEqual(hourly.at[origin, zero_col], 0.0)
                if station.startswith("yeouido"):
                    self.assertTrue(np.isnan(hourly.at[origin, missing]))
                    self.assertEqual(hourly.at[origin, regular], 515.0)
                    self.assertEqual(hourly.at[origin - pd.Timedelta(hours=1), regular], 100.0)
                else:
                    self.assertEqual(hourly.at[origin, regular], 105.0)
                    self.assertEqual(hourly.at[origin - pd.Timedelta(hours=1), missing], 103.0)

    def test_weather_features_use_business_dates_and_complete_last_day(self):
        origin = pd.Timestamp("2025-07-26 05:00")
        midnight = pd.Timestamp("2025-07-27 00:00")
        last_day_end = pd.Timestamp("2025-07-29 00:00")
        for station in STATIONS:
            with self.subTest(station=station):
                spec = load_forecast_spec(station)
                traffic, weather = source_data(origin, spec)
                weather.loc[[midnight, last_day_end], "기온(°C)"] = 60.0
                weather.at[midnight, "강수량(mm)"] = 7.0
                inputs = feature_inputs(origin, spec, traffic, weather)
                targets = pd.DatetimeIndex([midnight, origin + pd.Timedelta(hours=48)])
                rows = build_feature_rows(inputs, spec, targets)

                hours = range(5, 24) if station.startswith("yeouido") else range(1, 24)
                mean = (sum(hours) + 60.0) / (len(hours) + 1)
                self.assertEqual(rows.at[midnight, "운영시간"], 24)
                self.assertEqual(rows.at[midnight, "요일"], 5)
                self.assertAlmostEqual(rows.at[midnight, "일평균기온"], mean)
                self.assertAlmostEqual(rows.at[targets[-1], "일평균기온"], mean)
                self.assertEqual(rows.at[midnight, "낮평균기온"], 13.5)
                self.assertEqual(rows.at[midnight, "낮중앙기온"], 13.5)
                self.assertEqual(rows.at[midnight, "낮기온_회복폭"], 13.5 - hours.start)
                self.assertEqual(rows.at[midnight, "temp_med_prev3"], 22.0)
                self.assertAlmostEqual(rows.at[midnight, "temp_med_next3"], 38.0 if station.startswith("yeouido") else 2.0)
                self.assertEqual(rows.at[midnight, "일누적강수량"], 7.0)

    def test_gap_keeps_hour_slots_and_rain_median_skips_missing(self):
        origin = pd.Timestamp("2025-07-26 06:00")
        target = pd.Timestamp("2025-07-26 12:00")
        spec = load_forecast_spec("gangnam_shinbundang")
        traffic, weather = source_data(origin, spec)
        gap = pd.date_range(target - pd.Timedelta(hours=4), target + pd.Timedelta(hours=1), freq="h")
        weather = weather.drop(gap)
        rain = "강수량(mm)"
        weather.loc[[gap[0] - pd.Timedelta(hours=1), target + pd.Timedelta(hours=2)], rain] = 2.0
        weather.at[target + pd.Timedelta(hours=3), rain] = 6.0
        inputs = feature_inputs(origin, spec, traffic, weather)
        row = build_feature_rows(inputs, spec, pd.DatetimeIndex([target])).iloc[0]

        self.assertTrue(gap.isin(inputs.weather.index).all())
        self.assertTrue(np.isnan(row[rain]))
        self.assertEqual(row["rain_next3_sum"], 8.0)
        self.assertEqual(row["rain_med_next3"], 4.0)
        self.assertTrue(np.isnan(row["delta_temp"]))
        self.assertEqual(row["일평균기온"], (sum(range(1, 24)) - sum(range(8, 14))) / 18)

    def test_bundles_predict_for_all_three_stations(self):
        origin = pd.Timestamp("2025-12-31 23:00")
        for station in STATIONS:
            with self.subTest(station=station):
                model = load_forecast_model(station)
                traffic, weather = source_data(origin, model.spec)
                forecast = predict_forecast(
                    model, feature_inputs(origin, model.spec, traffic, weather), 48
                )
                self.assertEqual(len(forecast), 48)
                self.assertEqual(forecast.iloc[0]["route"], "wd")
                self.assertEqual(forecast.iloc[5]["route"], "we")
                self.assertEqual(forecast.iloc[-1]["bucket"], "h48")
                closed = forecast.loc[forecast.index.hour.isin([1, 2, 3, 4])]
                self.assertTrue((closed[["boarding_pred", "alighting_pred"]] == 0.0).all().all())
                self.assertTrue(np.isfinite(forecast[["boarding_pred", "alighting_pred"]]).all().all())

    def test_http_and_workflow_share_read_only_forecast(self):
        station = "yeouido_line9"
        origin = pd.Timestamp("2025-07-26 05:00")
        spec = load_forecast_spec(station)
        traffic, weather = source_data(origin, spec)
        config = main.STATION_CONFIG["yeouido"]
        traffic_records = table_rows(traffic, config["db_to_model_col"])
        weather_records = table_rows(weather, main.WEATHER_DB_COLUMNS)
        for row in weather_records:
            row["station_group"] = "yeouido"
        tables = {
            config["traffic_table"]: traffic_records,
            "weather_hourly": weather_records,
        }
        db = SimpleNamespace(table=lambda name: ReadQuery(tables[name]))
        with (
            patch.object(main, "get_supabase", return_value=db),
            patch.object(main, "get_latest_available_traffic_hour", return_value=origin.tz_localize(main.KST)),
            patch.dict(os.environ, {"TARGET_STATION": station, "HORIZON_HOURS": "48"}, clear=True),
        ):
            client = TestClient(main.app)
            response = client.get(f"/api/predict/{station}?horizon_hours=48")
            self.assertEqual(response.status_code, 200)
            result = response.json()
            self.assertEqual(result["origin_ts"], "2025-07-26T05:00:00+09:00")
            self.assertEqual(result["forecasts"][-1]["target_ts"], "2025-07-28T05:00:00+09:00")
            self.assertEqual(result["forecasts"][-1]["bucket"], "h48")
            with contextlib.redirect_stdout(io.StringIO()) as stdout:
                run_experiment()
            self.assertIn(result["origin_ts"], stdout.getvalue())
            self.assertIn(result["forecasts"][-1]["target_ts"], stdout.getvalue())
            self.assertEqual(client.get(f"/api/predict/{station}?horizon_hours=49").status_code, 422)
            self.assertEqual(client.get("/api/predict/missing").status_code, 404)
            tables["weather_hourly"] = []
            self.assertEqual(client.get(f"/api/predict/{station}").status_code, 503)

    def test_legacy_preview_serializes_unfilled_values_as_null(self):
        origin = pd.Timestamp("2025-07-26 05:00")
        spec = load_forecast_spec("yeouido_line5")
        traffic, weather = source_data(origin, spec)
        traffic[traffic.columns[0]] = np.nan
        inputs = feature_inputs(origin, spec, traffic, weather)
        with (
            patch.dict(main.SYNC_STATE["yeouido"], {"status": "ready"}),
            patch.object(main, "load_forecast_inputs", return_value=inputs),
        ):
            response = TestClient(main.app).get("/api/predict-inputs/yeouido")
        self.assertEqual(response.status_code, 200)
        parsed = json.loads(response.content)
        self.assertIsNone(parsed["latest_traffic_sample"][traffic.columns[0]])
        self.assertEqual(parsed["traffic_window"]["hours"], 505)


if __name__ == "__main__":
    unittest.main()
