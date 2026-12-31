# 보간 모델 생성 스크립트

`build_traffic_imputer.py`, `build_gangnam_traffic_imputer.py`는 교통량 결측 보간 모델 생성용이다. 실시간 API 서버 실행과 분리한다. 실행 전 스크립트의 입력 경로와 컬럼, 출력 경로를 확인하고 기존 모델을 백업한다. 생성 결과는 `models/`에서 관리한다.
