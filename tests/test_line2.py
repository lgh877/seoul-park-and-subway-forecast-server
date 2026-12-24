import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient
import line2_inference as model
import line2_service as service
from kma_observations import parse_kma_text
import main

class Line2Tests(unittest.TestCase):
    def setUp(self):
        self.origin=pd.Timestamp("2026-12-24 20:00")
        idx=pd.date_range(self.origin-pd.Timedelta(hours=504),self.origin,freq="h")
        self.traffic=pd.DataFrame({"유입_차량수":np.arange(505,dtype=float),
                                   "유출_차량수":np.arange(505,dtype=float)+50},index=idx)
        self.weather=[1.,0.,0.]

    def test_features_and_real_bundle(self):
        spec,bundle=model.load_model()
        targets=[self.origin+pd.Timedelta(hours=h) for h in (1,4,8,24,25,48)]
        features=model.build_features(self.traffic,self.weather,self.origin,targets,spec)
        self.assertEqual(len(features),12)
        self.assertEqual(bundle["feature_columns"],spec["feature_matrix_schema"]["ordered_columns"])
        h25=features.loc[features.horizon.eq(25)].iloc[0]
        self.assertTrue(np.isnan(h25["inflow_target_lag_24"]))
        self.assertEqual(h25["inflow_target_lag_48"],481.)
        self.assertEqual(features.iloc[0]["inflow_origin_mean_3"],503.)
        # 00:00 and 03:00 belong to the preceding service day.
        self.assertEqual(features.loc[features.horizon.eq(4),"day_type"].iloc[0],0)
        self.assertEqual(features.loc[features.horizon.eq(8),"day_type"].iloc[0],1)
        result=model.predict(self.traffic,self.weather,self.origin,targets)
        self.assertEqual(len(result),6)
        self.assertTrue(all(isinstance(r["승차인원예측"],int) and r["승차인원예측"]>=0 for r in result))

    def test_weather_and_missing(self):
        self.assertEqual(model.feels_like(12,40,2,2),12)
        self.assertTrue(np.isnan(model.feels_like(12,101,2,2)))
        traffic=self.traffic.copy()
        traffic.iloc[-2,0]=np.nan
        spec,_=model.load_model()
        rows=model.build_features(traffic,self.weather,self.origin,[self.origin+pd.Timedelta(hours=1)],spec)
        self.assertTrue(np.isnan(rows.iloc[0]["inflow_origin_mean_3"]))
        self.assertEqual(rows.iloc[0]["outflow_origin_mean_3"],553.)

    def test_endpoint_validation_and_routing(self):
        client=TestClient(main.app)
        with patch.object(service,"load_inputs",return_value=(self.origin,self.traffic,self.weather)):
            response=client.post("/api/v1/stations/0222/forecasts",json={"target_times":["2026-12-24T12:00:00Z","2026-12-25T00:00:00+09:00"]})
            self.assertEqual(response.status_code,200)
            self.assertEqual([x["예측시차"] for x in response.json()["predictions"]],[1,4])
            self.assertEqual(client.get("/api/predict/gangnam_line2?horizon_hours=2").status_code,200)
            self.assertEqual(client.post("/api/v1/stations/0222/forecasts",json={"target_times":["2026-12-24T21:00:00"]}).status_code,400)
            self.assertEqual(client.post("/api/v1/stations/0222/forecasts",json={"target_times":["2026-12-24T21:00:00+09:00","2026-12-24T12:00:00Z"]}).status_code,400)
            self.assertEqual(client.post("/api/v1/stations/0222/forecasts",json={"target_times":["2026-12-28T12:00:00Z"]}).status_code,422)
        with patch.object(service,"load_inputs",side_effect=RuntimeError("missing")):
            self.assertEqual(client.get("/api/predict/gangnam_line2").status_code,503)

    def test_kma_missing_is_not_zero(self):
        header="# YYMMDDHHMI STN TA HM WS RN SD_TOT"
        records=parse_kma_text(header+"\n202612241400 108 -1 50 2 0 0\n202612241500 108 -1 50 2 -9 0",108)
        self.assertEqual(len(records),1)
        self.assertEqual(records[0]["snow_cm"],0)
        self.assertEqual(records[0]["ts"],"2026-12-24T14:00:00+09:00")

if __name__ == "__main__":
    unittest.main()
