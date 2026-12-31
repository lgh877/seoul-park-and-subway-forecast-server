# 여의도 주차장 및 지하철 승하차 예측 서비스

## 핵심 설계와 문제 해결

| 구현 목표 | 적용 방식 | 설계 효과 |
|---|---|---|
| 서버 실행 여부와 무관한 데이터 축적 | GitHub Actions와 외부 스케줄러를 이용해 수집 작업 분리 | 웹 서버의 수집 책임 축소 |
| 반복 추론 억제 | 요청 시 최신 기준 시각의 예측을 생성하고 Supabase에 저장·재사용 | 동일 기준 시각의 중복 연산 감소 |
| 불완전한 교통량 대응 | 과거 교통 패턴 기반 보간 모델과 입력 검증 | 결측으로 인한 추론 중단 완화 |
| 지역·노선별 특성 반영 | 노선별 모델과 입력 명세 분리, 주차장별 추론 경로 구성 | 모델별 요구사항을 독립적으로 관리 |
| 직관적인 공간 정보 전달 | Flutter Web과 Google Maps를 연동하고 도로·차량·예측 오버레이 구현 | 숫자 중심 예측을 지도 위에서 비교 |
| 운영 기능 보호 | 사용자·관리자 웹 분리 및 백엔드 로컬 접근 검사 | 외부 사용자에게 관리 기능이 노출될 위험 축소 |

### 데이터 파이프라인

수집과 추론의 실행 시점을 분리했다. 주차 관측은 정해진 수집 슬롯을 기준으로 저장하고, 교통량·기상은 동기화 작업에서 확보한다. 예측 요청은 저장된 입력을 사용하며 최신 예측 결과를 재사용한다. 화면용 교통량과 현재 기상은 별도 조회 경로로 분리해 UI 갱신이 모델 입력 수집을 반복하지 않도록 구성했다.

### 기술적 한계

외부 API의 결측·지연, 모델 입력의 최신성 및 달력 등록 상태에 따라 예측이 제한될 수 있다. 현재 기상은 수치예보 기반이며 실제 관측과 다를 수 있다. 위 설계 효과는 구조적 이점이며 정량적 성능 개선율을 측정한 결과는 아니다.

## 구성 및 참고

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
