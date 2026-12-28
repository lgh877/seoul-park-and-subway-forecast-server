# 여의도 1·3주차장 수집 및 3주차장 예측

기존 주차 패치와 두 SQL이 적용된 프로젝트용입니다. 주차 전용 GitHub Actions를 cron-job.org에서 호출합니다. 기상·교통량 작업은 기존 주기를 유지합니다. FastAPI를 시작해도 주차 수집은 실행되지 않으며 PARKING3_AUTO_SYNC는 더 이상 사용하지 않습니다.

## 1. 데이터베이스

Supabase SQL Editor에서 별도 제공한 parking_migration.sql을 실행합니다. parking_observations에 source를 추가하고, 원본 정보가 없는 과거 기록의 source_time과 raw_value에 NULL을 허용합니다. yeouido_p3_observations를 보존하고 이력을 복사합니다. 데이터 전환 중 이전 서버가 계속 기록했다면 종료 후 SQL을 한 번 더 실행하세요.

기존 원본 미상 공통 테이블 기록과 실시간 수집값을 우선합니다. 그 다음은 원본 크롤링 CSV, 이전 테이블의 portal·csv, 병합 CSV의 크롤링·과거 API, 이전 seed 순입니다. 동일 등급에서는 먼저 저장한 유효값을 유지합니다. 0대도 유효합니다. 실시간 수집에서 숫자가 없는 표시는 NULL로 남고 재시도할 때 보완됩니다.

## 2. 주차 수집기 먼저 전환

기존 서버 가상환경과 main.py 폴더에서 실행합니다. 로컬 .env와 GitHub Actions Secrets에 SUPABASE_URL, SUPABASE_KEY가 필요합니다. SQL 실행 권한이 있는 서버용 service_role 키를 사용하세요. 브라우저, 저장소, cron-job.org에 Supabase 키를 넣지 마세요. 기존 키가 공개용이면 별도 서버용 키 설정을 확인하세요.

~~~powershell
python -m pip install -r requirements.txt
python parking_crawler.py probe
~~~

probe는 저장하지 않습니다. 주차장 두 곳의 수치와 원본 시각을 확인합니다. collect는 실제 저장하며 한국시간 정각 및 30분부터 10분 이내에 실행합니다. 50초 간격으로 최대 10회 시도하며 지연 한도를 넘기면 중단합니다. 원본 시각도 조회 시각보다 10분 넘게 오래됐거나 1분 넘게 앞서면 거절합니다. 일부 실패 시 성공한 주차장 기록은 유지하고 작업 실패를 표시합니다. 누락된 과거 구간을 현재값으로 채우지 않습니다.

GitHub에 패치로 변경된 소스와 숨김 폴더 .github/workflows/collect_parking.yml, requirements-parking.txt를 포함해 커밋하고 기본 브랜치로 푸시합니다. 모델이나 .env를 커밋하지 마세요. 이전에 .gitignore 변경을 제외했다면 /models/parking3.joblib을 .git/info/exclude에 추가하고 git status로 확인하세요. 수집에는 모델이 필요 없습니다.

Actions에서 Yeouido parking to Supabase를 정각 또는 30분 직후 수동 실행하고 아래 조회문으로 두 주차장의 저장을 확인합니다. 이때까지 기존 수집 경로를 유지하세요.

~~~sql
select lot_id, ts at time zone 'Asia/Seoul' as kst, available_spaces, source_time, checked_at, source
from public.parking_observations order by ts desc, lot_id limit 12;
~~~

### cron-job.org 추가 작업

기존 sync_data.yml을 호출하는 작업을 복제하고 아래 설정으로 변경합니다. 기존 작업 자체는 수정하지 않습니다.

- POST https://api.github.com/repos/lgh877/seoul-park-and-subway-forecast-server/actions/workflows/collect_parking.yml/dispatches
- 시간대 Asia/Seoul, 매시 02분·32분, 매일. 표현식은 2,32 * * * *
- 요청 본문은 {"ref":"main"} 입니다. 기본 브랜치 변경 시 실제 브랜치를 사용하세요.
- 기존 GitHub 요청용 인증 헤더를 사용합니다. GitHub 토큰에는 해당 저장소의 Actions 쓰기 권한이 필요합니다.

~~~http
Accept: application/vnd.github+json
Authorization: Bearer <GitHub 토큰>
Content-Type: application/json
~~~

HTTP 요청 성공은 워크플로우 호출 성공을 뜻합니다. 실제 수집 결과는 Actions 로그와 위 SQL로 확인합니다. 실행이 지연되면 실행 당시 시각으로만 수집합니다. 워크플로우 자체에는 schedule이 없습니다. 정상 저장 확인 후 기존 서버를 패치 버전으로 재시작하고 예전 주차 전용 외부 호출이 있다면 중지하세요.

## 3. 이력과 모델

모델2 ZIP을 풀고 아래 경로를 실제 위치로 바꿉니다. 최초 이력 적재 시 입력값만 읽고 정답값은 사용하지 않습니다. 이미 이력이 충분하면 import는 생략 가능합니다.

~~~powershell
$src = "C:\Downloads\공유용_제3주차장_최종안모델2\통합모델\제3주차장_유형이력_MAE모델"
New-Item -ItemType Directory -Force .\models | Out-Null
Copy-Item "$src\모델.joblib" .\models\parking3.joblib
python parking3.py check "$src\데이터\주차_병합.csv"
python parking_crawler.py import "$src\데이터\주차_병합.csv"
~~~

별도 제공된 parking3.joblib도 동일합니다. 기존 모델은 교체 전 따로 보관하세요. SHA-256은 20b2ac6b57e7bfc81691cead2059dbfe874c01ce373cedf38748be6c714df69c 입니다. check의 기대값은 2026-12-28 10시 현재 378대, 이후 1~6시간 순서로 341, 341, 345, 347, 350, 388대입니다.

Drive에서 내려받은 기존 CSV도 python parking_crawler.py import "경로"로 적재할 수 있습니다. 수집기준시각, 조회시각, 주차장명, 주차가능대수가 필요하며 정보제공시간과 사이트표시값은 있으면 보존합니다. 원본 크롤링 CSV 시각에는 +09:00 또는 Z가 필요합니다. 기준과 조회 시각이 10분 넘게 차이나는 행은 제외합니다. 두 import 명령 모두 두 주차장에 적용됩니다.

## 4. 서버와 사용자 웹

~~~powershell
python -m unittest discover -s tests -p test_parking3.py
Push-Location user_web
flutter pub get
flutter test test/data_test.dart
Pop-Location
python build_web.py --user-only
python build_web.py --check --user-only
.\start_server.bat
~~~

별도 PowerShell에서 확인합니다.

~~~powershell
Invoke-RestMethod http://127.0.0.1:8000/api/predict/yeouido_parking1/current
Invoke-RestMethod http://127.0.0.1:8000/api/predict/yeouido_parking3/current
Invoke-RestMethod http://127.0.0.1:8000/api/predict/yeouido_parking3 | ConvertTo-Json -Depth 5
~~~

현재값은 최근 56일 내 마지막 숫자 관측을 사용하고 기준 시각이 1시간 이상 지났으면 수집 지연으로 표시합니다. 3주차장 추론 입력에만 785대 상한을 적용합니다. 현재와 1·2시간 전 관측이 필요하므로 공백이 있으면 약 2시간 연속 수집 후 확인하세요. 필수 이력 부족, 최신값 지연, 달력 또는 모델 오류 시 예측은 503을 반환합니다. 현재값은 별도로 조회 가능합니다. 연말에는 다음 연도 관리자 달력도 등록하세요. 1주차장은 관측값만 표시합니다.
