# P3 v2 stage 2
Apply after stage1. Copy parking3_daily.joblib to models/. Existing parking3_v2.joblib stays.
Road profile and historical daily usage are included in the patch. The usage CSV is UTF-8 (converted from CP949).
Weather is fetched independently from Open-Meteo with 31 past days, cached for 30 minutes; missing weather skips weather-dependent corrections. Existing Supabase snowfall collection is unchanged. No new SQL.
Traffic model is NOT enabled: existing C-07 lacks outbound traffic. Do not substitute unrelated traffic. No retention changes needed until that input is available.
Daily usage history must be updated manually with actual daily arrivals; do not derive it from parking vacancy. Missing daily prediction skips quiet-Saturday correction. Historical holiday definitions are retained and administrator dates are added for supplied years.
Restart backend; no Flutter rebuild. Model variant road indicates road estimator, not all corrections necessarily active.
