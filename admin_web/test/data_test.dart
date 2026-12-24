import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

import 'package:seoul_map/calendar.dart';

void main() {
  test("저장소 양식 일치 및 미검토 초안", () {
    expect(
      template(2027),
      File(
        "assets/calendar_template.json",
      ).readAsStringSync().replaceAll('\r\n', '\n').trim(),
    );
    final doc = jsonDecode(File("test/fixture.json").readAsStringSync());
    doc["reviewed"] = false;
    expect(validate(jsonEncode(doc), 2026, draft: true)["reviewed"], false);
    expect(() => validate(jsonEncode(doc), 2026), throwsFormatException);
  });
  test('연도 및 명절 검증 · 테스트용 일부 날짜', () {
    final raw = File('test/fixture.json').readAsStringSync();
    expect(validate(raw, 2026)['year'], 2026);
    expect(() => validate(raw, 2027), throwsFormatException);
    expect(
      () => validate(raw.replaceFirst('2026-02-16', '2026-02-30'), 2026),
      throwsFormatException,
    );
    expect(() => validate(template(2026), 2026), throwsFormatException);
  });
}
