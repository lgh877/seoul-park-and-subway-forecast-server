-- KMA observation source. Run once in the Supabase SQL editor.
create table if not exists public.weather_observations_hourly (
    station_group text not null,
    ts timestamptz not null,
    temp_c double precision not null,
    humidity_pct double precision not null check (humidity_pct between 0 and 100),
    wind_ms double precision not null check (wind_ms >= 0),
    rain_mm double precision not null check (rain_mm >= 0),
    snow_cm double precision not null check (snow_cm >= 0),
    source text not null,
    primary key (station_group, ts)
);

alter table public.weather_observations_hourly enable row level security;
grant usage on schema public to service_role;
grant all privileges on table public.weather_observations_hourly to service_role;
