# 여의도 1주차장 로컬 API 운영

- 기존 parking_forecasts.sql을 한 번 실행합니다. 이미 실행했다면 재실행 불필요.
- 원본 모델을 models/park1_uncapped_v1.joblib에 배치합니다. GitHub Secret 및 모델 커밋 불필요.
- 기존 서버 Python과 의존성은 유지합니다. 모델 제작 환경은 Python 3.14이므로 별도 로컬 환경을 준비합니다.

```powershell
py -3.14 -m venv .venv-park1
.\.venv-park1\Scripts\python.exe -m pip install -r requirements-parking1.txt
python -m pip install holidays==0.110
python -m unittest discover -s tests -p test_parking1.py
python build_web.py --user-only
.\start_server.bat
```

서버 자체가 Python 3.14라면 해당 환경에 joblib/cloudpickle 호환 의존성을 설치한 후 직접 로드합니다. 다른 버전이면 API가 로컬 Python 3.14 subprocess를 호출합니다. PARK1_PYTHON으로 실행 파일 경로를 변경할 수 있습니다. 모델 SHA 검증 유지.

GET /api/predict/yeouido_parking1 요청 시 현재 정각의 저장 결과를 우선 반환하고, 없으면 정각 전 10분~후 20분의 관측을 선별하여 추론 및 저장합니다. 직전 정각 결과만 previous_base로 사용합니다. 요청이 없던 시간은 발행되지 않으며 다음 요청에서 직전 결과가 없으면 빈 배열을 사용합니다. 과거 발행을 소급 생성하지 않습니다. 현재 관측이 없으면 503입니다. 기존 관리자 달력 및 공휴일 fallback 유지.

크롤러는 기존 02/32분 호출만 수행합니다. 기존 Secret PARK1_MODEL_B64는 삭제해도 됩니다. 기존 SUPABASE 설정은 유지합니다. 3주차장 및 지하철 변경 없음.
