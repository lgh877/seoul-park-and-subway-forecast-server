"""Run the same station forecast as the FastAPI endpoint from GitHub Actions."""

import os

from main import load_station_predictions, to_kst_iso
from model_inference import load_forecast_spec


def run_experiment() -> None:
    station = os.getenv("TARGET_STATION", "yeouido_line5").strip()
    horizon_hours = int(os.getenv("HORIZON_HOURS", "6"))
    if station == "gangnam_line2":
        import pandas as pd
        from line2_service import load_inputs
        from line2_inference import predict
        if not 1 <= horizon_hours <= 48:
            raise ValueError("horizon_hours는 1~48이어야 합니다.")
        origin, traffic, weather = load_inputs()
        targets = pd.date_range(origin + pd.Timedelta(hours=1), periods=horizon_hours, freq="h")
        print(f"[예측] 강남 [2호선] | 기준시각 {to_kst_iso(origin)}")
        print(pd.DataFrame(predict(traffic, weather, origin, targets)).to_string(index=False))
        return
    spec = load_forecast_spec(station)
    inputs, forecast = load_station_predictions(station, horizon_hours)

    print(f"[예측] {spec['station_label']} | 기준시각 {to_kst_iso(inputs.origin)} | +1h ~ +{horizon_hours}h")
    for notice in inputs.notices:
        print(notice)

    output = forecast.assign(target_ts=[to_kst_iso(ts) for ts in forecast.index])
    columns = ["horizon", "target_ts", "bucket", "route", "boarding_pred", "alighting_pred"]
    print(output[columns].to_string(index=False, float_format=lambda number: f"{number:.1f}"))


if __name__ == "__main__":
    run_experiment()
