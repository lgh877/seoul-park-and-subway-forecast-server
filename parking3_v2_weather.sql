BEGIN;
ALTER TABLE public.weather_hourly ADD COLUMN IF NOT EXISTS snowfall_cm DOUBLE PRECISION;
COMMENT ON COLUMN public.weather_hourly.snowfall_cm IS 'Open-Meteo 시간별 강설량(cm). 미수집 시 NULL.';
COMMIT;
