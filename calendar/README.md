# 연간 달력

## 달력 기반 특성 관리

평일·휴일 및 명절에 따라 달라지는 이용 패턴을 추론에 반영하기 위해 연간 달력을 구조화된 JSON으로 관리한다. Supabase 테이블과 관리자 등록 UI를 연결하고 검증된 달력을 사용하도록 구성해 연도 변경 시 모델 코드를 직접 수정하는 부담을 줄였다. 미등록 또는 잘못된 달력은 예측 가능 범위를 제한할 수 있다.

## 구성 및 참고

`annual_calendars.sql`은 Supabase 달력 테이블 정의, `calendar_template.json`은 입력 양식, `line2_seed_*.json`은 2호선 초기 달력 자료다. 루트의 `calendar_utils.py`, `calendar_seed.py`, `calendar_cleanup.py`와 관리자 달력 화면에서 사용한다. 연말에는 다음 연도 예측에 필요한 달력도 검토한다. 공휴일·명절 정보와 reviewed 상태를 확인한 후 등록한다.
