"""Administrator-supplied calendar. No network or holidays dependency."""
import json
import os
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent / 'calendar'
KEYS = ('kr_holidays','kr_new_year_day','kr_myeongjeol','kr_myeongjeol_dday','kr_myeongjeol_prev','kr_myeongjeol_next','retail_closed_dates')

class CalendarUnavailable(RuntimeError):
    pass

def calendar_source():
    value = os.getenv('CALENDAR_SOURCE', 'file').strip().lower()
    if value not in ('file', 'supabase'):
        raise CalendarUnavailable('CALENDAR_SOURCE는 file 또는 supabase여야 합니다.')
    return value

def calendar_directory():
    return Path(os.getenv('CALENDAR_DIR') or ROOT)

def validate_calendar(doc, year):
    if not isinstance(doc, dict) or type(doc.get('year')) is not int or doc['year'] != year or type(doc.get('schema_version')) is not int or doc.get('schema_version') != 1 or doc.get('reviewed') is not True:
        raise ValueError('연도/schema_version/reviewed 확인 필요')
    def dates(values):
        if not isinstance(values, list):
            raise ValueError('날짜 목록은 배열이어야 합니다')
        result = set()
        for value in values:
            d = date.fromisoformat(value)
            if d.isoformat() != value or d.year != year or value in result:
                raise ValueError(f'날짜 형식, 연도 또는 중복 오류: {value}')
            result.add(value)
        return result
    if not isinstance(doc.get('holidays'), list) or any(not isinstance(x, dict) for x in doc['holidays']):
        raise ValueError('holidays에는 date와 name을 가진 객체를 입력하세요.')
    holidays = dates([x['date'] for x in doc['holidays']])
    if any(not isinstance(x['name'], str) or not x['name'].strip() for x in doc['holidays']):
        raise ValueError('공휴일 명칭 필요')
    new_year = {f'{year}-01-01'}
    if not new_year <= holidays:
        raise ValueError('신정 누락')
    festival = set(new_year); dday = set(new_year); prev=set(); nxt=set(); lunar=set()
    festivals=doc['festivals']
    if not isinstance(festivals, list) or len(festivals)!=2 or {x['kind'] for x in festivals} != {'seollal','chuseok'}:
        raise ValueError('설날 및 추석 각각 하나 필요')
    for item in festivals:
        center = next(iter(dates([item['main_date']])))
        d = date.fromisoformat(center)
        p=(d-timedelta(days=1)).isoformat(); n=(d+timedelta(days=1)).isoformat()
        days=dates(item['holiday_dates'])
        if not {p,center,n} <= days or not days <= holidays or days & lunar or days & new_year:
            raise ValueError('명절 날짜 또는 공휴일 목록 불일치')
        festival |= days; lunar |= days; dday.add(center); prev.add(p); nxt.add(n)
    # Line 2 may have a different historical definition of lunar holiday.
    line2_lunar=dates(doc.get('line2_lunar_holiday_dates', sorted(lunar)))
    if not line2_lunar <= holidays or line2_lunar & new_year:
        raise ValueError('2호선 음력 명절은 신정을 제외한 공휴일이어야 합니다')
    retail=dates(doc.get('retail_closed_dates', sorted(new_year|prev|dday)))
    return dict(zip(KEYS,(holidays,new_year,festival,dday,prev,nxt,retail))), line2_lunar

def read_year(year, *, line2=False):
    if calendar_source() == 'supabase':
        try:
            from main import get_supabase
            rows = get_supabase().table('annual_calendars').select('document').eq('year', year).execute().data
            if rows:
                return validate_calendar(rows[0]['document'], year)
        except Exception as exc:
            raise CalendarUnavailable(f'{year}년 DB 달력 조회/검증 실패 · annual_calendars와 서버 권한을 확인하세요.') from exc
    path=calendar_directory() / f'{year}.json'
    if not path.exists() and line2:
        path = ROOT / f"line2_seed_{year}.json"
    if not path.exists():
        return None
    try:
        return validate_calendar(json.loads(path.read_text(encoding='utf-8')), year)
    except (ValueError, TypeError, KeyError, OSError) as exc:
        raise CalendarUnavailable(f'{year}년 달력 오류: {exc}') from exc

def calendar_rules(years, legacy=None, *, line2=False):
    result={k:set() for k in KEYS}; lunar=set()
    for year in sorted(set(years)):
        supplied=read_year(year, line2=line2)
        if supplied is None:
            if legacy is None or year > 2026 or year < 2023:
                raise CalendarUnavailable(f'{year}년 관리자 달력 미등록')
            rules={k:{v for v in legacy.get(k,[]) if v.startswith(f'{year}-')} for k in KEYS}
            if not rules['kr_holidays']:
                raise CalendarUnavailable(f'{year}년 기존 달력 미등록')
            if line2:
                raise CalendarUnavailable(f'{year}년 2호선 관리자 달력 미등록')
            extra=set()
        else:
            rules,extra=supplied
        for k in KEYS: result[k].update(rules[k])
        lunar.update(extra)
    return result,lunar
