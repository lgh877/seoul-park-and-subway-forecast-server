from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch
import pandas as pd
import main
import line2_service

class OpenMeteoSnowTests(TestCase):
    def setUp(self):
        self.now = datetime(2026,12,24,17,30,tzinfo=main.KST)
        self.times = [(self.now.replace(minute=0)+timedelta(hours=i)).isoformat()[:16]
                      for i in (-1,0,1)]
        self.payload = {"hourly_units":{"snow_depth":"m"},"hourly":{
            "time":self.times, "temperature_2m":[1,2,3],
            "precipitation":[0,0,0.4], "relative_humidity_2m":[50,51,52],
            "wind_speed_10m":[1,2,3], "snow_depth":[0,0.12,None]}}
        self.response = MagicMock()
        self.response.json.return_value = self.payload
        self.db = MagicMock()
        self.table = self.db.table.return_value

    def test_snow_conversion_both_station_groups_and_null(self):
        with patch.object(main,"now_kst",return_value=self.now), \
             patch.object(main.requests,"get",return_value=self.response) as get, \
             patch.object(main,"get_supabase",return_value=self.db):
            for group in ("yeouido","gangnam"):
                self.assertEqual(main.refresh_weather_for_station(group),3)
                self.assertIn("snow_depth",get.call_args.kwargs["params"]["hourly"])
                call=self.table.upsert.call_args
                self.assertEqual(call.kwargs["on_conflict"],"station_group,ts")
                self.assertEqual([r["snow_cm"] for r in call.args[0]],[0.0,12.0,None])
                self.assertEqual(call.args[0][0]["station_group"],group)

    def test_failure_does_not_delete_existing(self):
        self.table.upsert.return_value.execute.side_effect=RuntimeError("DB error")
        with patch.object(main,"now_kst",return_value=self.now), \
             patch.object(main.requests,"get",return_value=self.response), \
             patch.object(main,"get_supabase",return_value=self.db):
            with self.assertRaises(RuntimeError):
                main.refresh_weather_for_station("gangnam")
        self.table.delete.assert_not_called()

    def test_line2_loads_existing_weather_table(self):
        origin=pd.Timestamp("2026-12-24 16:00")
        index=pd.date_range(origin-pd.Timedelta(hours=504),origin,freq="h")
        traffic=pd.DataFrame({"유입_차량수":100.,"유출_차량수":120.},index=index)
        weather=pd.DataFrame({"temp_c":[1.],"humidity_pct":[60.],"wind_ms":[2.],
                              "rain_mm":[0.],"snow_cm":[12.]},index=[origin])
        with patch.object(main,"get_latest_available_traffic_hour",return_value=origin.tz_localize(main.KST)), \
             patch.object(main,"fetch_hourly_rows",side_effect=[traffic,weather]) as fetch:
            actual,_,values=line2_service.load_inputs()
        self.assertEqual(actual,origin)
        self.assertEqual(values[1:],[0.,12.])
        self.assertEqual(fetch.call_args_list[1].args[0],"weather_hourly")

    def test_bad_snow_units_abort_before_write(self):
        self.payload["hourly_units"]["snow_depth"]="cm"
        with patch.object(main,"now_kst",return_value=self.now), \
             patch.object(main.requests,"get",return_value=self.response), \
             patch.object(main,"get_supabase",return_value=self.db):
            with self.assertRaises(RuntimeError):
                main.refresh_weather_for_station("gangnam")
        self.db.table.assert_not_called()
