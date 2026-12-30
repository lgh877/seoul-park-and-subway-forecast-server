"""Optional P3 inputs; failures never disable the base forecast."""
import json
import logging
from pathlib import Path
from functools import lru_cache
import time
import pandas as pd
import numpy as np
import requests
from parking3_daily import expected

log = logging.getLogger(__name__)

@lru_cache(maxsize=1)
def road():
    return json.loads((Path(__file__).parent/'models/parking3_road_profile.json').read_text(encoding="utf-8"))

def kind(t, special):
    return 6 if t.date().isoformat() in special else max(4,t.weekday())

def road_values(at, target, special):
    p=road()
    level=lambda t: p['평일' if kind(t,special)==4 else '주말'][t.hour]
    return level(target), level(target)-level(at)

@lru_cache(maxsize=2)
def weather(bucket):
    r=requests.get('https://api.open-meteo.com/v1/forecast',params=dict(latitude=37.5285,longitude=126.9328,timezone='Asia/Seoul',wind_speed_unit='ms',hourly='temperature_2m,precipitation,snowfall,wind_speed_10m',past_days=31,forecast_days=3),timeout=15)
    r.raise_for_status()
    h=r.json()['hourly']; f=pd.DataFrame(h).set_index(pd.to_datetime(h['time'])).drop(columns='time').astype(float)
    return h,f

def context(at,special):
    try:
        h,f=weather(int(time.time()//1800))
    except Exception:
        log.exception('P3 weather unavailable'); return None,None
    cars=None
    if kind(at,special)==5:
        try: cars=expected(at.date(),h,special)
        except Exception: log.exception('P3 daily prediction unavailable')
    return f,cars

def rate(at,target,special,f,cars):
    k=kind(target,special); r=1.; calm=kind(at,special)==5 and target-at>pd.Timedelta(hours=1) and cars is not None and cars<800
    if k==4 and target.month==12:
        if 26<=target.day<=30: r*=.81
        elif target.day<=25 and target.weekday()==3: r*=.92
    if calm: r*=.3
    if f is not None:
        a=pd.Timestamp(at).tz_localize(None); z=pd.Timestamp(target).tz_localize(None)
        if k==4:
            start=z.normalize()-pd.Timedelta(hours=12); end=a+pd.Timedelta(hours=6)
            snow=f['snowfall'].reindex(pd.date_range(start+pd.Timedelta(hours=1),end,freq='h'))
            if len(snow) and snow.notna().all() and snow.sum()>=.5: r*=.87
        if k==5 and z.month in (12,1,2) and not calm:
            high=f['temperature_2m'].reindex(pd.date_range(z.normalize()+pd.Timedelta(hours=9),z.normalize()+pd.Timedelta(hours=18),freq='h'))
            if high.notna().all() and high.max()<0: r*=.74
    return r
