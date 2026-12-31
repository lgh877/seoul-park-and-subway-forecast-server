# 워크플로

- `collect_parking.yml`: 주차 관측 수집.
- `sync_data.yml`: 교통량·기상 동기화.
- `manual_impute.yml`: 결측 확인 및 수동 보간.
- `test_predict.yml`, `test_predict_single.yml`: 예측 검증.

실행 조건, Python 버전 및 Secrets 이름은 각 YAML을 기준으로 확인한다. 외부 스케줄러의 실제 등록 상태는 Actions 실행 기록과 별도로 확인한다. 수집과 예측 요청을 혼동하지 않는다.
