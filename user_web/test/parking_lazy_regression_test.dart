import 'dart:async';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:seoul_map/parking_comparison.dart';

void main() {
  test('관측 조회 도중 예측을 요청해도 중복 관측 없이 두 예측을 조회한다', () async {
    final outstanding = <String, Completer<http.Response>>{};
    final calls = <String>[];
    final client = MockClient((request) {
      final path = request.url.path;
      calls.add(path);
      return outstanding.putIfAbsent(path, Completer<http.Response>.new).future;
    });
    final data = ParkingComparisonData();
    await http.runWithClient(() async {
      final current = data.refresh(() {}, includeForecasts: false);
      await Future<void>.delayed(Duration.zero);
      expect(calls.length, 2);
      final forecasts = data.refresh(() {});
      await Future<void>.delayed(Duration.zero);
      expect(calls.length, 4);
      expect(calls.toSet().length, 4);
      final origin = DateTime.utc(2026, 12, 31, 1);
      for (final entry in outstanding.entries) {
        final lot = entry.key.contains('parking1') ? 1 : 3;
        final body = <String, dynamic>{
          'lot': lot, 'origin_ts': origin.toIso8601String(),
          'stale': false, 'observed': 200, 'capacity': lot == 1 ? 462 : 785,
          'forecasts': [
            for (int h = 1; h <= 6; h++) {
              'hours_ahead': h, 'target_ts': origin.add(Duration(hours: h)).toIso8601String(),
              'available': 200 + h,
            },
          ],
        };
        entry.value.complete(http.Response(jsonEncode(body), 200));
      }
      await Future.wait([current, forecasts]);
      expect(data.busy, false);
      expect(data.errors, isEmpty);
      expect(data.value(1, 6), 206);
      expect(data.value(3, 1), 201);
    }, () => client);
  });
}
