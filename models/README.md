# 예측 모델

`*_spec*.json`은 지하철 모델의 입력 및 추론 명세, `*.joblib`은 학습 결과물이다. 여의도 5·9호선과 강남 신분당선은 residual 모델, 강남 2호선은 별도 명세를 사용한다. `*traffic_fallback_imputer.joblib`은 교통량 결측 보간용이다. `parking3_daily_usage.csv`, `parking3_road_profile.json`은 3주차장 보정 자료다.

주차 모델 바이너리는 저장소에 모두 포함되어 있지 않으므로 [1주차장](../PARKING1.md), [3주차장 v2](../PARKING3_V2.md), [보정 명세](../PARKING3_V2_STAGE2.md)에 따라 별도로 준비한다. 신뢰할 수 있는 joblib만 로드하고 학습 환경과 라이브러리 버전을 확인한다. 입력 순서나 단위를 임의 변경하지 않는다.
