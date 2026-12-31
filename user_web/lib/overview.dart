// 전체 보기: 낮에는 두 주차장과 지하철 표(A), 야간에는 3주차장을 크게(C).
import 'dart:math' as math;

import 'package:flutter/material.dart';

import 'data.dart';
import 'look.dart';
import 'map_design.dart';
import 'parking_comparison.dart';
import 'subway_preview.dart';

typedef Bar = ({String hour, num value, bool now});

/// The reading, then only the forecasts for later hours.
List<Bar> parkingBars(ParkingComparisonData data, int lot) {
  final seen = data.time(lot, 0), value = data.value(lot, 0);
  return [
    if (seen != null && value != null) (hour: '${seen.hour}시', value: value, now: true),
    for (final r in data.forecasts[lot] ?? <Reading>[])
      if (seen == null || r.date.isAfter(seen)) (hour: '${r.date.hour}시', value: r.a, now: false),
  ];
}

class ForecastBars extends StatelessWidget {
  final List<Bar> bars;
  final num top;
  final double height;
  const ForecastBars({super.key, required this.bars, required this.top, required this.height});
  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    final most = bars.fold<num>(top, (a, b) => math.max(a, b.value));
    return Row(crossAxisAlignment: CrossAxisAlignment.end, children: [
      for (int i = 0; i < bars.length; i++) ...[
        if (i > 0) const SizedBox(width: 6),
        Expanded(child: Column(mainAxisSize: MainAxisSize.min, children: [
          FittedBox(fit: BoxFit.scaleDown, child: Text(fmt(bars[i].value), style: TextStyle(fontSize: 14, fontWeight: FontWeight.bold, color: look.text))),
          const SizedBox(height: 3),
          Container(height: math.max(2, height * bars[i].value / most), constraints: const BoxConstraints(maxWidth: 72),
            decoration: BoxDecoration(color: bars[i].now ? look.accent : look.bar, borderRadius: const BorderRadius.vertical(top: Radius.circular(4)))),
          const SizedBox(height: 4),
          FittedBox(fit: BoxFit.scaleDown, child: Text(bars[i].hour, style: TextStyle(fontSize: 12, color: look.soft))),
        ])),
      ],
    ]);
  }
}

class Overview extends StatelessWidget {
  final ParkingComparisonData parking;
  final SubwayPreview subway;
  final void Function(int point) onDetail;
  const Overview({super.key, required this.parking, required this.subway, required this.onDetail});

  String seenText(int lot) {
    final t = parking.time(lot, 0);
    if (t == null) return parking.busy ? '조회 중' : '관측 자료 없음';
    return '${stamp(t)} 관측${parking.old(lot, 0) ? ' · 이전 자료입니다' : ''}';
  }

  Widget outlook(int lot, Look look) {
    final seen = parking.time(lot, 0), now = parking.value(lot, 0);
    Reading? later;
    if (seen != null) {
      for (final r in parking.forecasts[lot] ?? <Reading>[]) {
        if (r.date == seen.add(const Duration(hours: 3))) later = r;
      }
    }
    final style = TextStyle(fontSize: 14, color: look.soft);
    if (later == null || now == null) {
      return Text(parking.forecasts[lot] == null ? (parking.busy ? '예측 조회 중' : '예측 자료가 아직 없습니다') : '', style: style);
    }
    final change = later.a.round() - now.round();
    return Text('3시간 뒤 약 ${fmt(later.a)}대 · ${change == 0 ? '변화 없음' : '${fmt(change.abs())}대 ${change < 0 ? '감소' : '증가'}'}', style: style);
  }

  Widget card(BuildContext context, {required Widget child, VoidCallback? onTap, double pad = 20}) {
    final look = Look.of(context);
    return Material(color: look.night ? look.card.withAlpha(225) : look.card, borderRadius: BorderRadius.circular(16), clipBehavior: Clip.antiAlias,
      child: InkWell(onTap: onTap, child: Padding(padding: EdgeInsets.all(pad), child: child)));
  }

  Widget lotCard(BuildContext context, int lot) {
    final look = Look.of(context);
    final value = parking.value(lot, 0), level = parkingLevel(lot, value);
    final bars = parkingBars(parking, lot);
    return card(context, onTap: () => onDetail(lot == 1 ? 2 : 3), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Row(children: [
        Expanded(child: Text('여의도 $lot주차장', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: look.text))),
        if (value != null) Container(padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 3),
          decoration: BoxDecoration(color: level.color.withAlpha(28), borderRadius: BorderRadius.circular(14)),
          child: Text(level.text, style: TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: level.color))),
      ]),
      FittedBox(fit: BoxFit.scaleDown, child: value == null
        ? Text(parking.busy ? '조회 중' : '자료 없음', style: TextStyle(fontSize: 34, height: 1.8, color: look.soft))
        : Text.rich(TextSpan(children: [
            TextSpan(text: fmt(value), style: const TextStyle(fontSize: 64, height: 1.15, fontWeight: FontWeight.w800)),
            const TextSpan(text: ' 대 가능', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
          ]), style: TextStyle(color: look.accent))),
      Text(seenText(lot), style: TextStyle(fontSize: 12, color: look.soft)),
      outlook(lot, look),
      const SizedBox(height: 14),
      if (bars.length > 1) ForecastBars(bars: bars, top: capacity[lot]!, height: 90),
    ]));
  }

  Widget subwayTable(BuildContext context) {
    final look = Look.of(context), target = subway.origin?.add(const Duration(hours: 1));
    Widget cell(String s, {bool bold = false}) => SizedBox(width: 84, child: Text(s, textAlign: TextAlign.right,
      style: TextStyle(fontSize: 15, color: bold ? look.text : look.soft, fontWeight: bold ? FontWeight.bold : FontWeight.normal)));
    return card(context, child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text('지하철 1시간 뒤', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: look.text)),
      Text(target == null ? '예측 기준 시각 없음' : '${stamp(target)} 예측', style: TextStyle(fontSize: 12, color: look.soft)),
      const SizedBox(height: 8),
      Row(children: [Expanded(child: Text('노선', style: TextStyle(fontSize: 15, color: look.soft))), cell('승차(명)'), cell('하차(명)')]),
      for (final t in SubwaySheet.order) InkWell(onTap: () => onDetail(t.$3), child: Container(
        padding: const EdgeInsets.symmetric(vertical: 10),
        decoration: BoxDecoration(border: Border(top: BorderSide(color: look.fill))),
        child: Row(children: [
          Container(width: 10, height: 10, decoration: BoxDecoration(color: SubwayPreview.hues[t.$1], shape: BoxShape.circle)),
          const SizedBox(width: 8),
          Expanded(child: Text('${t.$2} ${SubwayPreview.titles[t.$1]}', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: look.text))),
          if (subway.at(t.$1, 1) case final r?) ...[cell(fmt(r.a), bold: true), cell(fmt(r.b), bold: true)]
          else Text(subway.missing(t.$1), style: TextStyle(fontSize: 14, color: look.soft)),
        ]))),
    ]));
  }

  Widget dayView(BuildContext context, bool wide) => Column(children: [
    if (wide) IntrinsicHeight(child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Expanded(child: lotCard(context, 1)), const SizedBox(width: 18), Expanded(child: lotCard(context, 3))]))
    else ...[lotCard(context, 1), const SizedBox(height: 14), lotCard(context, 3)],
    SizedBox(height: wide ? 18 : 14),
    subwayTable(context),
  ]);

  Widget nightView(BuildContext context, double width) {
    final look = Look.of(context), wide = width >= 760;
    final value = parking.value(3, 0), one = parking.value(1, 0), bars = parkingBars(parking, 3);
    final hero = Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
      Text('여의도 3주차장 · 지금 주차 가능', style: TextStyle(fontSize: 18, color: look.soft)),
      FittedBox(fit: BoxFit.scaleDown, child: Text(value == null ? (parking.busy ? '조회 중' : '자료 없음') : fmt(value),
        style: TextStyle(fontSize: value == null ? 48 : (wide ? 128 : 96), height: 1.15, fontWeight: FontWeight.w800, color: look.accent))),
      if (value != null) Text('총 785면 중 ${(value / 785 * 100).round()}% 비어 있음', style: TextStyle(fontSize: 18, color: look.text)),
      const SizedBox(height: 4),
      Text(seenText(3), style: TextStyle(fontSize: 12, color: look.soft)),
      outlook(3, look),
    ]);
    final chart = bars.length > 1 ? ForecastBars(bars: bars, top: 0, height: wide ? (MediaQuery.sizeOf(context).height - 450).clamp(200, 420).toDouble() : 130) : const SizedBox.shrink();
    Widget tile(String name, String big, String small, int point) => card(context, pad: 16, onTap: () => onDetail(point), child: Column(
      crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(name, style: TextStyle(fontSize: 14, color: look.soft)),
        FittedBox(fit: BoxFit.scaleDown, child: Text(big, style: TextStyle(fontSize: 25, fontWeight: FontWeight.bold, color: look.text))),
        Text(small, style: TextStyle(fontSize: 12, color: look.soft)),
      ]));
    final columns = width >= 900 ? 5 : width >= 560 ? 3 : 2;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      const SizedBox(height: 10),
      if (wide) Row(crossAxisAlignment: CrossAxisAlignment.end, children: [SizedBox(width: 320, child: hero), const SizedBox(width: 30), Expanded(child: chart)])
      else ...[hero, const SizedBox(height: 20), chart],
      const SizedBox(height: 26),
      Wrap(spacing: 12, runSpacing: 12, children: [
        for (final w in [
          tile('여의도 1주차장', one == null ? (parking.busy ? '조회 중' : '자료 없음') : '${fmt(one)}대', seenText(1), 2),
          for (final t in SubwaySheet.order)
            if (subway.at(t.$1, 1) case final r?) tile('${t.$2} ${SubwayPreview.titles[t.$1]}', '하차 ${fmt(r.b)}명', '승차 ${fmt(r.a)}명 · 1시간 뒤', t.$3)
            else tile('${t.$2} ${SubwayPreview.titles[t.$1]}', subway.missing(t.$1), '1시간 뒤', t.$3),
        ]) SizedBox(width: ((width - 12 * (columns - 1)) / columns).floorToDouble(), child: w),
      ]),
    ]);
  }

  @override
  Widget build(BuildContext context) => SingleChildScrollView(padding: const EdgeInsets.all(18), child: Center(
    child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 1200), child: LayoutBuilder(builder: (context, c) =>
      Look.of(context).night ? nightView(context, c.maxWidth) : dayView(context, c.maxWidth >= 760)))));
}
