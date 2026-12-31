# 여의도 주차장 및 지하철 승하차 예측 서비스

여의도 1·3주차장 주차 가능 면수(1~6시간)와 여의도역 5·9호선, 강남역 2호선·신분당선 승하차 인원(1~48시간)을 제공한다. FastAPI, Supabase, Flutter Web, Google Maps를 사용한다.

## 데이터 흐름

GitHub Actions → 교통량·기상·주차 관측 수집 → Supabase → 요청 시 예측 및 최신 결과 재사용 → 사용자 웹. 화면 표시용 교통량과 현재 기상은 모델 입력 수집과 분리한다.

## 디렉토리

- [user_web](user_web/README.md): 사용자 화면
- [admin_web](admin_web/README.md): 관리자 화면
- [models](models/README.md): 모델 및 명세
- [calendar](calendar/README.md): 연간 달력
- [scripts](scripts/README.md): 보간 모델 생성
- [tests](tests/README.md): 백엔드 테스트
- [.github](.github/README.md): 자동화
- [web_dist](web_dist/README.md): 배포 결과물

## 실행 및 유지보수

- `main.py`: FastAPI 진입점, 수집·예측 연동. `web_api.py`: 웹 배포 및 관리 접근 제어.
- `model_inference.py`, `line2_inference.py`, `line2_service.py`: 지하철 추론. `forecast_latest.py`: 최신 예측 저장 및 재사용.
- `parking1.py`, `parking1_model.py`, `parking3.py`, `parking3_inputs.py`, `parking3_daily.py`: 주차장 추론. `parking_crawler.py`, `parking_data.py`: 관측 수집·저장.
- `sync_job.py`, `traffic_auto_impute.py`: 교통량·기상 동기화 및 결측 처리. `traffic_ui.py`, `night_weather.py`: 화면 표시 전용 데이터.
- `calendar_utils.py`, `calendar_seed.py`, `calendar_cleanup.py`: 달력 검증 및 관리.

Python 환경과 모델별 의존성을 준비하고 Supabase 및 외부 API 환경변수를 설정한다. 비밀키는 커밋하지 않는다. Windows에서는 `start_server.bat` 또는 `python -m uvicorn main:app --host 127.0.0.1 --port 8000 --no-proxy-headers`로 실행한다. 사용자 `/user/`, 관리자 `/admin/`, API 문서 `/docs`를 사용한다. 관리자 및 API 문서는 외부에 공개하지 않는다.

웹 수정 후 `python build_web.py --user-only`(사용자만) 또는 `python build_web.py`(양쪽)를 실행하고 서버를 재시작한다. `python build_web.py --check`로 배포 파일을 검사한다.

## 상세 문서

[웹 통합](WEB_INTEGRATION.md) · [1주차장](PARKING1.md) · [3주차장](PARKING3.md) · [3주차장 v2](PARKING3_V2.md) · [v2 보정](PARKING3_V2_STAGE2.md) · [강설 데이터](OPENMETEO_SNOW_README.md)
