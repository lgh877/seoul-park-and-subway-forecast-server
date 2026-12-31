import unittest
from unittest.mock import patch

import night_weather as nw


class CurrentWeatherPrecipitation(unittest.TestCase):
    def check(self, code, expected, **values):
        with patch.object(nw.requests, 'get') as get:
            get.return_value.json.return_value = {'current': {
                'time': '2026-12-31T12:00', 'temperature_2m': 0,
                'weather_code': code, **values}}
            result = nw.fetch()
            self.assertEqual(result['code'], expected)
            self.assertEqual(result['raw_code'], code)
            self.assertEqual(result['snowfall_cm'], values.get('snowfall'))
            self.assertEqual(get.call_count, 1)
            params = get.call_args.kwargs['params']
            self.assertNotIn('hourly', params)
            self.assertIn('snowfall', params['current'].split(','))

    def test_snow_over_cloud(self):
        self.check(3, 71, snowfall=.1)

    def test_snow_over_rain(self):
        self.check(61, 71, snowfall=.1, rain=.2)

    def test_existing_snow(self):
        self.check(75, 75, snowfall=0, rain=.1)

    def test_rain_over_cloud(self):
        self.check(3, 61, snowfall=0, rain=.2)

    def test_missing(self):
        self.check(3, 3)

    def test_dry(self):
        self.check(3, 3, snowfall=0, rain=0)

    def test_precipitation_alone(self):
        self.check(3, 3, precipitation=.2)

    def test_interval(self):
        self.assertEqual(nw.KEEP, 300)
