# 백엔드 테스트

## 검증 전략

데이터 수집, 입력 검증, 추론, 최신 결과 재사용 및 웹 접근 제어를 기능별 테스트로 분리했다. 외부 서비스 장애나 결측 등 정상 경로 밖의 조건도 검증 대상으로 삼아 변경 시 회귀 위험을 줄이는 구조다. 테스트 파일의 존재가 모든 테스트의 현재 통과를 의미하지는 않는다.

## 구성 및 참고

`test_forecast.py`, `test_line2.py`: 지하철 추론. `test_parking*.py`: 주차장 추론·수집·보정. `test_calendar*.py`, `test_manual_calendar.py`: 달력. `test_traffic*.py`, `test_manual_impute.py`: 교통량 및 결측. `test_night_weather.py`, `test_current_weather_precipitation.py`, `test_openmeteo_snow.py`: 기상. `test_management_access.py`, `test_maps_runtime.py`, `test_web_integration.py`: 웹 및 접근 제어.

루트에서 의존성을 설치한 뒤 `python -m unittest discover -s tests`로 실행한다. 모델 파일과 환경변수가 필요한 테스트는 해당 조건을 먼저 준비한다. 단위 테스트 통과는 실제 외부 API 및 DB 연동 성공을 보장하지 않는다.
