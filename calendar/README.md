# 연간 달력

`annual_calendars.sql`은 Supabase 달력 테이블 정의, `calendar_template.json`은 입력 양식, `line2_seed_*.json`은 2호선 초기 달력 자료다. 루트의 `calendar_utils.py`, `calendar_seed.py`, `calendar_cleanup.py`와 관리자 달력 화면에서 사용한다. 연말에는 다음 연도 예측에 필요한 달력도 검토한다. 공휴일·명절 정보와 reviewed 상태를 확인한 후 등록한다.
