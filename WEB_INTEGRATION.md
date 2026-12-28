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
- 서버 PC에서 `http://127.0.0.1:8000/admin/` 및 `/docs`를 직접 엽니다. 관리자 정적 파일, 달력 API, Swagger, ReDoc 및 OpenAPI 문서는 루프백 연결과 로컬 Host를 모두 요구하며 Cloudflare 또는 전달 헤더가 있으면 403으로 거절합니다. 관리자 개발 서버는 기존 5174 포트를 사용합니다.
- `start_server.bat`의 `--host 127.0.0.1 --no-proxy-headers`를 유지하세요. 터널은 사용자 경로만 허용한 공개 프록시에 연결하세요. 로컬 Host로 바꾸고 전달 헤더를 모두 지우는 프록시는 직접 접속과 구별할 수 없으므로 관리 경로를 전달하지 마세요.
- 예측 창의 노선과 표시 모드는 좌우로 밀어 바꿉니다. 시간 숫자를 탭하면 목록이 열리고 위로 끌면 증가, 아래로 끌면 감소합니다. 구간 양 끝이 교차하면 반대쪽도 함께 이동합니다.
- 추이 그래프에서 두 손가락을 벌리거나 돋보기 버튼을 누르면 시간축만 확대됩니다. 6시간 간격은 양 끝을 포함한 정시 자료 7개입니다. 짧은 구간은 그대로 표시합니다. 좌우로 끌어 이동하고 전체 버튼으로 복원합니다. 시간별 수치 표는 선택한 구간 전체를 유지합니다.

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

### Google Maps 설정과 기존 배포본 교체

사용자 웹은 시작할 때 공통 API 주소의 `GET /api/config/maps`를 비동기로 호출합니다.
FastAPI는 공개용 `browserKey` 한 항목만 반환하고 응답 캐시를 금지합니다.
키가 없거나 연결이 실패하면 모의 지도를 유지합니다. 메뉴에서 Google Maps를 선택하면 설정을 다시 요청할 수 있습니다.
키가 브라우저의 네트워크 탭과 Google 요청에 표시되므로 서버 전용 키를 넣지 마세요.

1. 노출된 키는 비활성 상태로 유지하고 이전 사용량을 확인합니다.
2. Google Cloud에서 새 웹 전용 키에 웹사이트 제한과 Maps JavaScript API 제한을 함께 적용합니다.
   운영용은 실제 서비스 도메인만 허용합니다. 개발용 키에는 사용하는 주소만 등록합니다.
   예를 들어 BAT 실행은 `http://127.0.0.1:8000/*`, Flutter 개발은 `http://localhost:5173/*`입니다.
3. 기존 루트 `.env`에 `GOOGLE_MAPS_BROWSER_KEY=발급받은_웹_전용_키` 한 줄을 추가합니다.
   기존 서버 설정을 보존하고 이 파일은 커밋하지 않습니다. 이전 GOOGLE_MAPS_API_KEY 변수는 사용하지 않습니다.
4. 서버를 중지하고 최초 전환 시 다음 명령을 순서대로 실행합니다. 실패하면 배포를 중단합니다.

```powershell
python build_web.py --user-only
python build_web.py --check --user-only
.\start_server.bat
```

기존 저장소는 배포본을 추적합니다. 재빌드 후 검사한 `web_dist/user` 변경분도 소스와 함께 반영하세요.
이 패치는 기존 키를 다시 담지 않도록 생성된 파일의 diff를 제외했습니다. 과거 Git 이력은 유지됩니다.
브라우저에서 강력 새로고침하고 이전 CDN 캐시가 있다면 삭제하세요.
이후 키 교체 시에는 .env 수정 후 BAT 재시작과 페이지 새로고침으로 반영됩니다.

빌드 시 복사 전에, 서버 시작 시 사용자 웹 마운트 전에 Google 키 문자열 형식과 .env 파일을 검사합니다.
검출되면 해당 사용자 웹은 HTTP 503을 반환합니다. 이 검사는 모든 종류의 비밀을 탐지하지는 않습니다.
두 웹의 전체 빌드는 `python build_web.py`, 전체 검사는 `python build_web.py --check`입니다.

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
