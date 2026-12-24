# 서울 이동 예측 통합 실행

첨부 백엔드의 Git 기준 커밋은 `eeca7eb99c76f60d59d65c0e81f1f1ae82e1624e`입니다. 패치는 Flutter 두 프로젝트와 배포 파일을 포함합니다. 기존 모델, 달력 초기 데이터, 환경 변수 파일, GitHub Actions는 유지됩니다. 예전 웹 확장 설치 스크립트는 실행하지 않습니다.

## 시작

백엔드 루트의 `main.py` 옆에 패치를 놓고 기존 서버를 중지합니다. PowerShell에서 아래 명령을 차례대로 실행합니다. 첫 번째 명령이 실패하면 다음 명령을 실행하기 전에 대상 파일과 기존 변경을 확인하세요. 첫 두 명령은 적용 전 한 번만 실행합니다.

```powershell
git -c core.autocrlf=true apply --check .\seoul_web_integration_final.patch
git -c core.autocrlf=true apply .\seoul_web_integration_final.patch
python -m pip install -r requirements.txt
.\start_server.bat
```

기존 서버의 Python 환경에서 설치하세요. 시작 파일은 루트의 `.venv`를 우선 사용하며, 활성화된 Conda 환경이 있으면 유지합니다. 두 환경 모두 없을 때는 사용자 홈에 있는 Anaconda base가 있으면 활성화합니다. 특정 환경을 지정하려면 해당 환경에서 다음 명령으로 직접 실행하세요.

```powershell
$env:OMP_NUM_THREADS="2"
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

| 화면 | 주소 |
| --- | --- |
| 사용자 지도 | http://127.0.0.1:8000/user/ |
| 관리자 달력 및 평가 | http://127.0.0.1:8000/admin/ |
| API 문서 | http://127.0.0.1:8000/docs |
| 데이터 동기화 상태 | http://127.0.0.1:8000/api/status |

두 화면은 같은 서버의 API를 호출합니다. 루트는 사용자 화면으로 이동합니다. 기존 기상·교통량 동기화 및 정리 작업은 서버 시작 시와 정시 일정에 따라 기존 DB에 반영됩니다. 스케줄러가 중복 실행되지 않도록 서버는 한 프로세스로 실행하세요.

## 달력

- `.env`의 기존 `SUPABASE_URL`, `SUPABASE_KEY`, `SEOUL_API_KEY`를 유지하세요. 서버 키를 브라우저 빌드에 넣지 마세요.
- `CALENDAR_SOURCE=supabase`는 서버 측 DB 계정으로 `annual_calendars`를 사용합니다. 테이블이 없는 경우 기존 `calendar/annual_calendars.sql`로 생성하고 서버 키에 읽기 및 쓰기 권한이 있는지 확인하세요. 저장 확인에 실패하면 503을 반환하며 다른 저장소에 자동 저장하지 않습니다.
- `CALENDAR_SOURCE=file`은 `CALENDAR_DIR` 또는 기본 `calendar` 폴더의 연도별 JSON을 원자적으로 교체합니다. 이 설정은 달력에만 적용됩니다. 교통량과 기상에는 Supabase가 계속 필요합니다.
- 관리자 웹에서 연도를 입력하고 양식에 맞춰 날짜를 작성합니다. `holidays` 원소에는 `{"date":"2027-01-01","name":"신정"}`처럼 날짜와 명칭이 모두 필요합니다. 연도는 DB와 동일한 1900~2200입니다. 검토 승인 시 같은 연도 저장본을 교체합니다. 서버에서 불러오기는 선택한 저장소의 관리자 등록본만 표시합니다.
- 기존 모델의 연휴 계산에 전후 7일이 필요하므로 연말에는 2027년 자료처럼 다음 해 달력이 먼저 필요할 수 있습니다. 연도별 공휴일 자료는 검토 후 등록하세요. 저장 후 예측 화면에서 다시 시도하면 재시작 없이 반영됩니다. 테스트용 일부 날짜를 운영에 쓰지 마세요.
- 토큰 입력은 없습니다. 관리자 API는 루프백 요청만 허용하며 브라우저에서는 같은 로컬 주소 또는 5174 개발 주소를 확인합니다. 외부에 프록시로 연결할 때는 `/admin/`과 `/api/admin/` 둘 다 외부 접근을 차단하거나 인증으로 보호하세요.

## API와 데이터 구분

| 요청 | 동작 |
| --- | --- |
| GET /api/traffic/latest | 두 지역, 8지점 15방향의 메모리 스냅샷. 결측은 null이며 이전 자료와 0을 구분합니다. |
| GET /api/predict/{station}?horizon_hours=48 | 네 노선 공통으로 origin_ts와 forecasts를 반환합니다. 각 행은 target_ts, boarding_pred, alighting_pred를 포함합니다. |
| GET /api/predict-single/{station}?hours_ahead=3 | 기준 시각에서 3시간 뒤의 한 행을 반환합니다. |
| POST /api/v1/stations/0222/forecasts | 강남 2호선의 기존 target_times 및 선택적 as_of 요청을 지원합니다. |
| PUT 및 GET /api/admin/calendars/{year} | 검토 완료 문서 저장과 저장본 조회. 검증 실패 422, 등록본 없음 404, 저장소 장애 503입니다. |

노선 ID는 `gangnam_line2`, `gangnam_shinbundang`, `yeouido_line5`, `yeouido_line9`입니다. 2호선 GET 응답의 한글 필드를 유지합니다. 전체 탭은 한국 시간 기준으로 일치하는 예측 시각만 합산합니다. 두 모델의 기준 시각이 다르면 표시 가능한 구간이 짧아집니다. 미등록 노선은 404, 범위 오류는 422입니다.

여의도 1·3주차장은 기존 사용자 웹의 6시간 예시값과 관리자 웹의 정적 평가 자료입니다. 첨부 서버에 주차장 실시간 예측 모델 및 API가 없습니다.

## 재빌드와 테스트

포함된 배포본은 Google Maps 키 없이 모의 지도로 시작합니다. 기존 Google Maps 기능을 사용하려면 브라우저용 키의 허용 주소를 설정하고 아래와 같이 다시 빌드한 뒤 서버를 재시작하세요. 사용자 웹 빌드에만 키가 포함됩니다. 배포본 커밋 시 키 노출에 주의하세요.

```powershell
$env:GOOGLE_MAPS_API_KEY="브라우저용_지도_키"
python build_web.py
```

Flutter 3.50.4, Dart 3.14.4로 빌드했습니다. `user_web`과 `admin_web`에서 개별 개발 서버를 띄울 경우 각각 `flutter run -d chrome --web-hostname localhost --web-port 5173`과 `flutter run -d chrome --web-hostname localhost --web-port 5174`를 사용하세요. 개발 서버의 기본 API는 http://127.0.0.1:8000 입니다. 필요하면 `--dart-define=API_BASE_URL=...`로 지정합니다. 사용자용 추가 출처는 `CORS_ALLOWED_ORIGINS` 또는 `WEB_ORIGINS`에 쉼표로 구분합니다.

테스트는 별도 PowerShell에서 실행하세요. 테스트용 HTTP 응답과 실제 모델을 사용하며 운영 DB에 연결할 필요가 없습니다.

```powershell
$env:CALENDAR_SOURCE="file"
$env:OMP_NUM_THREADS="2"
python -m unittest discover -s tests
Push-Location user_web
flutter test
Pop-Location
Push-Location admin_web
flutter test
Pop-Location
```

패치 적용 직후 변경을 되돌려야 한다면 Windows(CRLF/LF 혼재 작업 폴더)에서는 `git -c core.autocrlf=true apply --reverse --check .\seoul_web_integration_final.patch`로 검사하고 성공 시 `--check`를 제거해 실행합니다. 깨끗한 LF 체크아웃(Linux/macOS 또는 `core.autocrlf=false`)에서는 적용과 복구 모두 `git apply --check ./seoul_web_integration_final.patch`, `git apply ./seoul_web_integration_final.patch`, `git apply --reverse --check ./seoul_web_integration_final.patch`, `git apply --reverse ./seoul_web_integration_final.patch`를 사용합니다. 별도로 저장한 달력과 DB 변경 내용은 유지됩니다.
