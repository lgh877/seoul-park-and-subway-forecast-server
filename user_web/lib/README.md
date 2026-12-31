# 사용자 화면 소스

- `main.dart`: 화면 상태 및 데이터 갱신, 지도와 상세 화면 연결.
- `data.dart`: API 요청과 데이터 파싱.
- `google_map.dart`: Google Maps JS 연동. `schematic.dart`: 지도 대체 표시.
- `map_design.dart`: 지도 모드와 예측 선택 UI. `overview.dart`: 전체 보기.
- `forecast.dart`, `forecast_table.dart`: 상세 예측 및 표. `subway_preview.dart`: 지하철 예측 요약.
- `parking_comparison.dart`, `parking_cars.dart`: 주차 예측 및 차량 표시.
- `traffic.dart`, `traffic_snapshot.dart`: 교통량 표시 및 스냅샷.
- `look.dart`, `night_sky.dart`: 주야간 테마 및 기상 효과.

현재 기상은 `/api/weather/now`를 통해 조회하며 서버의 5분 갱신 캐시를 사용한다. 예측 모델용 기상과 별개다. 변경 후 사용자 웹을 재빌드한다.
