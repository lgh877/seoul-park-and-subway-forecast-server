import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:seoul_map/data.dart';
import 'package:seoul_map/map_design.dart';
import 'package:seoul_map/parking_comparison.dart';
import 'package:seoul_map/subway_preview.dart';

final origin = DateTime.utc(2026, 12, 31, 10);
ParkingComparisonData parking({bool stale = false}) => ParkingComparisonData()
  ..observations[1] = ParkingObservation(origin, 1540, stale)
  ..observations[3] = ParkingObservation(origin, 398, stale)
  ..forecasts[3] = [for (int h = 1; h <= 6; h++) Reading(origin.add(Duration(hours: h)), 300 + h)]
  ..stale[3] = stale;

Future<void> show(WidgetTester t, double width, Widget child) async {
  t.view.physicalSize = Size(width, 900);
  t.view.devicePixelRatio = 1;
  addTearDown(t.view.reset);
  await t.pumpWidget(MaterialApp(home: Scaffold(body: Align(alignment: Alignment.bottomCenter, child: child))));
  await t.pump();
}

void main() {
  test('여유·혼잡·만차 임박 기준', () {
    expect(parkingLevel(3, 197).text, '여유');
    expect(parkingLevel(3, 196).text, '혼잡');
    expect(parkingLevel(3, 78).text, '만차 임박');
    expect(parkingLevel(1, null).text, '자료 없음');
  });
  for (final width in [340.0, 700.0, 1280.0]) {
    testWidgets('주차 카드 $width: 넘침 없음, 시간 선택과 상세', (t) async {
      int? hour, lot;
      await show(t, width, ParkingSheet(data: parking(stale: true), hour: 0, onHour: (h) => hour = h, onDetail: (n) => lot = n));
      expect(find.textContaining('398'), findsOneWidget);
      expect(find.text('이전 자료입니다'), findsNWidgets(2));
      await t.tap(find.text('1시간 뒤'));
      await t.tap(find.text('3주차장'));
      expect((hour, lot), (1, 3));
      await show(t, width, ParkingSheet(data: parking(stale: true), hour: 2, onHour: (_) {}, onDetail: (_) {}));
      expect(find.textContaining('302'), findsOneWidget);
      expect(find.text('이전 예측입니다'), findsOneWidget);
      expect(find.text('자료 없음'), findsOneWidget);
    });
    testWidgets('지하철 카드 $width: 넘침 없음', (t) async {
      final data = SubwayPreview()..origin = origin;
      data.rows['gangnam_line2'] = [Reading(origin.add(const Duration(hours: 1)), 11956, 16134)];
      data.failed.add('yeouido_line5');
      int? point;
      await show(t, width, SubwaySheet(data: data, hour: 1, onHour: (_) {}, onDetail: (p) => point = p));
      expect(find.textContaining('11,956명'), findsOneWidget);
      expect(find.text('예측 없음'), findsNWidgets(3));
      await t.tap(find.text('강남 신분당선'));
      expect(point, 4);
    });
  }
}
