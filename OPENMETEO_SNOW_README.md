# Open-Meteo 적설량 연동

기준 커밋은 e1ca2a996ff02570f85909d8496b00276f332be9입니다.
기존 강남·여의도 시간별 기상 동기화에서 snow_depth를 함께 수집하여 m를 cm로 환산해 weather_hourly.snow_cm에 저장합니다.
기상청 실측 수집과 KMA_API_KEY 연동은 제거했습니다.

1. sql/migrate_weather_snow.sql을 Supabase SQL Editor에서 실행합니다. 이 SQL은 weather_observations_hourly 테이블과 해당 테이블의 모든 데이터를 삭제합니다.
2. 코드를 갱신하고 Hourly Weather & Traffic Sync를 수동 실행하거나 시간별 예약 실행을 기다립니다.
3. weather_hourly의 snow_cm을 확인합니다. 기존 행은 최초 갱신 전 NULL입니다.
4. GET /api/predict/gangnam_line2?horizon_hours=48 또는 POST /api/v1/stations/0222/forecasts를 사용합니다.

Open-Meteo 기상은 모델 계산에 기초한 기상 데이터이며 기상청 실측값을 보장하지 않습니다. 강남 2호선의 학습 명세는 기준 시각의 실측 기상을 요구하므로, 사용자의 요청에 따라 입력 데이터 출처를 변경한 것입니다. 이로 인한 정확도 차이는 평가되지 않았습니다.
snow_depth가 제공되지 않은 시각의 값은 NULL이며, 유효한 값이 없으면 강남 2호선은 사용 가능한 이전 기준 시각을 선택하거나 503을 반환합니다. 0은 실제 0이 제공된 경우에만 저장합니다. 응답의 origin_ts 또는 as_of로 선택된 기준 시각을 확인하세요.
기존 Open-Meteo 시간별 강수량은 직전 한 시간의 합계이고 snow_depth는 해당 시각 지표면의 적설 깊이입니다.
기상 데이터는 매 동기화에서 과거와 미래 구간을 upsert하고 그 구간 밖의 행을 삭제합니다. 행을 upsert하기 전에 기존 기상 데이터 전체를 비우지 않습니다.
미래 기상은 예측치이며 시시각각 변할 수 있습니다. 장기간의 과거 일기 예보를 재현하는 용도로 보관하지 않습니다.
