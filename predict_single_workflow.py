"""Run the single-lead API handler without starting a web server."""
import json
import os
from typing import get_args

from fastapi.responses import JSONResponse
from main import StationChoice, get_single_prediction


def run():
    station = os.environ["TARGET_STATION"]
    hours = int(os.environ["HOURS_AHEAD"])
    if station not in get_args(StationChoice) or not 1 <= hours <= 48:
        raise ValueError("Invalid station or hours_ahead (1-48)")
    result = get_single_prediction(station, hours)
    if isinstance(result, JSONResponse):
        raise RuntimeError(result.body.decode("utf-8"))
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    run()
