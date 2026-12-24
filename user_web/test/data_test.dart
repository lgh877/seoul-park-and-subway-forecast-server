import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:seoul_map/data.dart';

void main() {
  test('서버 응답 두 형식 및 동일 시각 합산', () {
    final a = Reading.parse({
      '예측시각': '2026-12-24T12:00:00+09:00',
      '승차인원예측': 21,
      '하차인원예측': 14,
    });
    final b = Reading.parse({
      'target_ts': '2026-12-24T03:00:00Z',
      'boarding_pred': 95,
      'alighting_pred': 71,
    });
    final result = combine([a], [b]).single;
    expect(result.a, 116);
    expect(result.b, 85);
    expect(result.date.hour, 12);
    expect(
      () => combine([a], [Reading(DateTime.utc(2024), 2)]),
      throwsException,
    );
  });
  test('8지점 15방향, 역방향 및 차량 밀도', () {
    final features = jsonDecode(
      File('assets/geo.json').readAsStringSync(),
    )['features'];
    final roads = [for (final f in features) Road(f)];
    expect(roads.length, 8);
    expect(roads.expand((r) => r.dirs).length, 15);
    expect(roads.singleWhere((r) => r.id == 'C-07').dirs, ['유입']);
    for (final r in roads) {
      expect(r.route('유출').first, r.route('유입').last);
    }
    expect(density(null), 0);
    expect(density(0), 0);
    expect(density(2700), greaterThan(density(500)));
  });
}
