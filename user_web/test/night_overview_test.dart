import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:seoul_map/data.dart';
import 'package:seoul_map/look.dart';
import 'package:seoul_map/map_design.dart';
import 'package:seoul_map/night_sky.dart';
import 'package:seoul_map/overview.dart';
import 'package:seoul_map/parking_comparison.dart';
import 'package:seoul_map/subway_preview.dart';

final origin = DateTime.utc(2026, 12, 31, 10);
ParkingComparisonData parking() => ParkingComparisonData()
  ..observations[1] = ParkingObservation(origin, 540, false)
  ..observations[3] = ParkingObservation(origin, 398, false)
  ..forecasts[3] = [for (int h = 1; h <= 6; h++) Reading(origin.add(Duration(hours: h)), 380 + h)];
SubwayPreview subway() => SubwayPreview()
  ..origin = origin
  ..rows['gangnam_line2'] = [Reading(origin.add(const Duration(hours: 1)), 11956, 16134)];

void main() {
  test('서울 일출·일몰: 천문연구원 알려진 시각과 3분 이내', () {
    void near(DateTime day, String rise, String set) {
      final s = sunTimes(day);
      int minutes(String t) => int.parse(t.split(':')[0]) * 60 + int.parse(t.split(':')[1]);
      expect((s.rise.hour * 60 + s.rise.minute - minutes(rise)).abs(), lessThanOrEqualTo(3), reason: '${s.rise}');
      expect((s.set.hour * 60 + s.set.minute - minutes(set)).abs(), lessThanOrEqualTo(3), reason: '${s.set}');
      expect((s.rise.day, s.set.day), (day.day, day.day));
    }
    near(DateTime.utc(2026, 12, 31), '07:47', '17:24');
    near(DateTime.utc(2026, 6, 21), '05:11', '19:57');
  });
  test('일몰부터 일출 전까지 야간', () {
    final sun = sunTimes(origin), minute = const Duration(minutes: 1);
    expect(isNight(sun.rise.subtract(minute)), true);
    expect(isNight(sun.rise), false);
    expect(isNight(sun.set.subtract(minute)), false);
    expect(isNight(sun.set), true);
    expect(isNight(DateTime.utc(2027, 1, 1)), true);
  });
  test('날씨 코드와 오래된 날씨', () {
    expect([0, 3, 45, 61, 82, 95, 73, 86, 999].map(skyOf), [Sky.clear, Sky.cloud, Sky.fog, Sky.rain, Sky.rain, Sky.rain, Sky.snow, Sky.snow, null]);
    final json = {'time': '2026-12-31T10:00', 'code': 71, 'temperature': -1.2};
    expect(NightWeather.parse(json, origin)!.label, '눈 -1°');
    expect(NightWeather.parse(json, origin.add(const Duration(hours: 3))), null);
    expect(NightWeather.parse({'code': null}, origin), null);
  });
  test('막대는 관측 뒤의 예측만', () {
    final data = parking()..observations[3] = ParkingObservation(origin.add(const Duration(hours: 2)), 400, false);
    expect(parkingBars(data, 3).map((b) => b.hour), ['12시', '13시', '14시', '15시', '16시']);
  });
  for (final width in [340.0, 600.0, 800.0, 1280.0]) {
    for (final look in [Look.day, Look.dark]) {
      testWidgets('전체 보기 $width ${look.night ? '야간' : '낮'}: 넘침 없음과 상세', (t) async {
        t.view.physicalSize = Size(width, 2400);
        t.view.devicePixelRatio = 1;
        addTearDown(t.view.reset);
        int? point;
        await t.pumpWidget(MaterialApp(theme: look.theme, home: Scaffold(body: Overview(parking: parking(), subway: subway(), onDetail: (p) => point = p))));
        expect(find.text('여의도 3주차장 · 지금 주차 가능'), findsOneWidget);
        expect(find.text('398'), findsWidgets);
        expect(find.text('예측 없음'), findsNWidgets(3));
        await t.tap(find.text('자세히 보기'));
        expect(point, 3);
        // 카드
        await t.tap(find.text('강남 2호선'));
        await t.pumpAndSettle();
        expect(find.text('강남 2호선 · 1시간 뒤 하차 인원'), findsOneWidget);
        expect(find.text('16,134'), findsOneWidget);
        await t.tap(find.text('자세히 보기'));
        expect(point, 0);
        await t.tap(find.text('여의도 3주차장'));
        await t.pumpAndSettle();
        // 옆으로 밀기와 화살표, 끝에서 처음으로
        await t.fling(find.text('여의도 3주차장 · 지금 주차 가능'), const Offset(-200, 0), 900);
        await t.pumpAndSettle();
        expect(find.text('여의도 1주차장 · 지금 주차 가능'), findsOneWidget);
        await t.fling(find.text('여의도 1주차장 · 지금 주차 가능'), const Offset(200, 0), 900);
        await t.pumpAndSettle();
        await t.timedDrag(find.text('여의도 3주차장 · 지금 주차 가능'), const Offset(-90, 0), const Duration(seconds: 2));
        await t.pumpAndSettle();
        expect(find.text('여의도 1주차장 · 지금 주차 가능'), findsOneWidget);
        await t.tap(find.byTooltip('이전'));
        await t.pumpAndSettle();
        await t.tap(find.byTooltip('이전'));
        await t.pumpAndSettle();
        expect(find.text('강남 신분당선 · 1시간 뒤 하차 인원'), findsOneWidget);
        await t.tap(find.byTooltip('다음'));
        await t.pumpAndSettle();
        expect(find.text('여의도 3주차장 · 지금 주차 가능'), findsOneWidget);
        await t.pumpWidget(MaterialApp(theme: look.theme, home: Scaffold(body: Overview(parking: ParkingComparisonData(), subway: SubwayPreview(), onDetail: (_) {}))));
        expect(find.text('자료 없음'), findsNWidgets(3));
      });
    }
  }
  testWidgets('날씨 효과 다섯 가지를 그림, 누르기를 막지 않음', (t) async {
    for (final sky in Sky.values) {
      var taps = 0;
      await t.pumpWidget(MaterialApp(home: Stack(children: [
        Positioned.fill(child: GestureDetector(behavior: HitTestBehavior.opaque, onTap: () => taps++)),
        Positioned.fill(child: NightSky(sky))])));
      await t.pump(const Duration(seconds: 7));
      await t.tapAt(const Offset(100, 100));
      expect((taps, t.takeException()), (1, null));
    }
  });
  testWidgets('전환 버튼', (t) async {
    Screen? picked;
    await t.pumpWidget(MaterialApp(home: Material(child: ModeSwitch(view: Screen.parking, onChanged: (v) => picked = v))));
    await t.tap(find.text('전체 보기'));
    expect(picked, Screen.overview);
  });
}
