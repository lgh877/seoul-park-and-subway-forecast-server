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

  test('3주차장 반시 기준, 실제 1~6시간만 허용', () {
    final items = [
      for (final h in [1, 2, 3, 4, 5, 6])
        {
          'hours_ahead': h,
          'target_ts': '2026-12-28T${10 + h}:30:00+09:00',
          'available': 320,
        },
    ];
    final json = {
      'origin_ts': '2026-12-28T10:30:00+09:00',
      'lot': 3,
      'capacity': 785,
      'forecasts': items,
    };
    final rows = parseParking3(json);
    expect(rows.map((r) => r.date.hour), [11, 12, 13, 14, 15, 16]);
    expect(rows.last.date.minute, 30);
    items.last['available'] = 786;
    expect(() => parseParking3(json), throwsFormatException);
    items.last['available'] = 322;
    items.last['hours_ahead'] = 5;
    expect(() => parseParking3(json), throwsFormatException);
  });

  test('1주차장 0대와 관측 누락 구분', () {
    final json = <String, dynamic>{
      'lot': 1, 'observed': 0, 'origin_ts': '2026-12-28T01:30:00Z', 'stale': true,
    };
    final item = ParkingObservation.parse(json, 1);
    expect(item.spaces, 0);
    expect(item.time.hour, 10);
    expect(item.stale, isTrue);
    json['observed'] = null;
    expect(() => ParkingObservation.parse(json, 1), throwsFormatException);
  });

  test('1주차장 정각 기준, 상한 없이 6개 시각 검증', () {
    final data = <String, dynamic>{
      'lot': 1, 'origin_ts': '2026-12-28T10:00:00+09:00',
      'forecasts': [
        for (var h = 1; h <= 6; h++)
          {'hours_ahead': h, 'target_ts': '2026-12-28T${10+h}:00:00+09:00', 'available': 801},
      ],
    };
    expect(parseParking(data, 1).last.a, 801);
    data['origin_ts'] = '2026-12-28T10:30:00+09:00';
    expect(() => parseParking(data, 1), throwsFormatException);
  });
}
