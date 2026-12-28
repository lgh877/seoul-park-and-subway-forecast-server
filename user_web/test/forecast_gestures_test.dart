import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:seoul_map/data.dart';
import 'package:seoul_map/forecast.dart';

void main() {
  testWidgets('시간 드래그, 탭, 느린 모드 전환과 구간 경계', (t) async {
    await t.pumpWidget(
      MaterialApp(home: Scaffold(body: Forecast(2, 0, (_) {}))),
    );
    await t.pumpAndSettle();
    final picks = find.byType(DropdownButton<int>);
    int value(int i) => t.widget<DropdownButton<int>>(picks.at(i)).value!;
    expect(value(0), 3);
    await t.drag(picks, const Offset(0, -46));
    await t.pumpAndSettle();
    expect(value(0), 5);
    await t.tap(picks);
    await t.pumpAndSettle();
    await t.tap(find.text('2').last);
    await t.pumpAndSettle();
    expect(value(0), 2);
    await t.timedDrag(
      find.textContaining('주차 가능 대수 예측'),
      const Offset(-80, 0),
      const Duration(seconds: 1),
    );
    await t.pumpAndSettle();
    expect(picks, findsNWidgets(2));
    await t.drag(picks.first, const Offset(0, -70));
    await t.pumpAndSettle();
    expect(value(0), 4);
    await t.drag(picks.last, const Offset(0, 120));
    await t.pumpAndSettle();
    expect([value(0), value(1)], [1, 1]);
  });

  testWidgets('돋보기 최소 6시간, 이동 경계, 초기화 및 핀치', (t) async {
    final rows = List.generate(
      48,
      (i) => Reading(DateTime(2026, 1, 1, i), i, 48 - i),
    );
    await t.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SingleChildScrollView(
            child: SizedBox(width: 335, child: Chart(rows, '승차', '하차')),
          ),
        ),
      ),
    );
    final finder = find.byWidgetPredicate(
      (w) => w is CustomPaint && w.painter is Plot,
    );
    Plot plot() => t.widget<CustomPaint>(finder).painter! as Plot;
    for (int i = 0; i < 3; i++) {
      await t.tap(find.byTooltip('확대'));
      await t.pumpAndSettle();
    }
    expect(plot().span, 6);
    for (final sign in [1, -1]) {
      for (int i = 0; i < 8; i++) {
        await t.drag(finder, Offset(sign * 300.0, 0));
        await t.pumpAndSettle();
      }
      expect(plot().left, sign == 1 ? 0 : 41);
    }
    await t.tap(find.text('전체'));
    await t.pumpAndSettle();
    expect(plot().span, 47);
    final center = t.getCenter(finder);
    final a = await t.startGesture(center - const Offset(20, 0));
    final b = await t.startGesture(center + const Offset(20, 0));
    for (double x = 30; x <= 140; x += 10) {
      await a.moveTo(center - Offset(x, 0));
      await b.moveTo(center + Offset(x, 0));
      await t.pump();
    }
    expect(plot().span, lessThan(47));
    expect(plot().span, greaterThanOrEqualTo(6));
    await a.up();
    await b.up();
  });
}
