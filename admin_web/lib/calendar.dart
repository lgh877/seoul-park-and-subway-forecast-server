import 'dart:convert';

import 'data.dart';

Json validate(String source, int year, {bool draft = false}) {
  final d = jsonDecode(source);
  Never fail(String s) => throw FormatException(s);
  if (d is! Json ||
      d['year'] is! int ||
      d['year'] != year ||
      year < 1900 ||
      year > 2200 ||
      d['schema_version'] != 1 ||
      d['reviewed'] is! bool ||
      (!draft && d['reviewed'] != true))
    fail('연도(1900~2200), schema_version 1, reviewed의 참·거짓 값을 확인하세요.');
  DateTime date(dynamic value) {
    final t = DateTime.tryParse('${value}T00:00:00Z');
    if (t == null ||
        t.year != year ||
        t.toIso8601String().substring(0, 10) != value)
      fail('날짜 오류 · $value');
    return t;
  }

  Set<DateTime> dates(dynamic list) {
    if (list is! List) fail('날짜는 배열로 입력하세요.');
    final set = list.map(date).toSet();
    if (set.length != list.length) fail('중복 날짜가 있습니다.');
    return set;
  }

  final holidays = d['holidays'];
  if (holidays is! List ||
      holidays.any(
        (v) => v is! Json || v['name'] is! String || v['name'].trim().isEmpty,
      ))
    fail('holidays에 date와 name을 입력하세요.');
  final all = dates([for (final h in holidays) h['date']]);
  final jan = DateTime.utc(year);
  if (!all.contains(jan)) fail('신정이 누락되었습니다.');
  final festivals = d['festivals'];
  final kinds = {'seollal', 'chuseok'};
  if (festivals is! List || festivals.length != 2) fail('설날과 추석을 각각 입력하세요.');
  final used = {jan};
  for (final f in festivals) {
    if (f is! Json || !kinds.remove(f['kind'])) fail('명절 종류를 확인하세요.');
    final main = date(f['main_date']);
    final days = dates(f['holiday_dates']);
    if (!days.containsAll([
          for (int i = -1; i <= 1; i++) main.add(Duration(days: i)),
        ]) ||
        !all.containsAll(days) ||
        days.any(used.contains))
      fail('명절 전날·당일·다음 날과 공휴일 목록을 확인하세요.');
    used.addAll(days);
  }
  if (d.containsKey('line2_lunar_holiday_dates')) {
    final days = dates(d['line2_lunar_holiday_dates']);
    if (days.contains(jan) || !all.containsAll(days)) fail('2호선 명절 날짜를 확인하세요.');
  }
  if (d.containsKey('retail_closed_dates')) dates(d['retail_closed_dates']);
  return d;
}

String template(int y) =>
    r'''{
  "schema_version": 1,
  "year": 2027,
  "reviewed": false,
  "holidays": [],
  "festivals": [
    {
      "kind": "seollal",
      "main_date": "",
      "holiday_dates": []
    },
    {
      "kind": "chuseok",
      "main_date": "",
      "holiday_dates": []
    }
  ],
  "line2_lunar_holiday_dates": []
}'''
        .replaceFirst('2027', y.toString());
