import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:seoul_map/data.dart';
import 'package:seoul_map/traffic_snapshot.dart';

void main() {
  test('노선별 기준 시각이 다르면 공통 시각만 합산한다', () {
    final t = DateTime.utc(2026, 12, 24, 20);
    List<Reading> series(int delta) => List.generate(
      48,
      (i) => Reading(t.add(Duration(hours: i + delta)), i, i * 2),
    );
    final overlap = combine(series(0), series(1));
    expect(overlap.length, 47);
    expect(overlap.first.date.hour, 21);
    expect(overlap.first.a, 1);
    expect(overlap.last.b, 186);
  });

  test('48시간 응답에서 중복 시각과 잘못된 노선을 거절한다', () {
    final t = DateTime.utc(2026, 12, 24, 11);
    final rows = List.generate(
      48,
      (i) => {
        'target_ts': t.add(Duration(hours: i + 1)).toIso8601String(),
        'boarding_pred': i,
        'alighting_pred': 0,
      },
    );
    final result = <String, dynamic>{
      'origin_ts': t.toIso8601String(),
      'forecasts': rows,
      'station': ids[0][0],
    };
    expect(parseForecast(result, ids[0][0]).first.date.hour, 21);
    expect(() => parseForecast(result, ids[0][1]), throwsFormatException);
    rows[1] = rows.first;
    expect(() => parseForecast(result, ids[0][0]), throwsFormatException);
  });

  test('교통량 0과 결측을 구분하고 부분 오류에서 이전 시각을 유지한다', () {
    final features = jsonDecode(
      File('assets/geo.json').readAsStringSync(),
    )['features'];
    final roads = [for (final f in features) Road(f)];
    final snapshot = TrafficSnapshot();
    snapshot.apply({
      'regions': {
        'yeouido': {
          'status': 'ready',
          'timestamp': '2026-12-24T11:00:00Z',
          'latest_traffic_sample': {'C-06_유입': 0, 'C-06_유출': 99},
          'data_quality': {'C-06_유출': 'missing'},
        },
        'gangnam': {'status': 'empty'},
      },
    }, roads);
    expect(snapshot.values['C-06_유입'], 0);
    expect(snapshot.values['C-06_유출'], isNull);
    expect(snapshot.status['gangnam'], '자료 없음');
    snapshot.apply({
      'regions': {
        'yeouido': {'status': 'error'},
      },
    }, roads);
    expect(snapshot.status['yeouido'], contains('20시 · 이전 자료'));
  });
}
