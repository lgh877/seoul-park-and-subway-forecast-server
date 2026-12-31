// 전체 보기: 한 곳을 크게 보여주고, 카드·화살표·옆으로 밀기로 다른 주차장과 역으로 바꿉니다. 낮/야간은 색만 다릅니다.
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

/// One place on the overview: a parking lot, or a subway route (index into SubwayPreview.routes).
typedef Place = ({String name, int? lot, int route, int point});
final List<Place> places = [
  (name: '여의도 3주차장', lot: 3, route: -1, point: 3),
  (name: '여의도 1주차장', lot: 1, route: -1, point: 2),
  for (final t in SubwaySheet.order) (name: '${t.$2} ${SubwayPreview.titles[t.$1]}', lot: null, route: t.$1, point: t.$3),
];

class Overview extends StatefulWidget {
  final ParkingComparisonData parking;
  final SubwayPreview subway;
  final void Function(int point) onDetail;
  const Overview({super.key, required this.parking, required this.subway, required this.onDetail});
  @override
  State<Overview> createState() => _OverviewState();
}

class _OverviewState extends State<Overview> {
  final scroll = ScrollController();
  int page = 0;
  bool forward = true;
  double pressed = 0;
  ParkingComparisonData get parking => widget.parking;
  SubwayPreview get subway => widget.subway;
  bool get still => MediaQuery.disableAnimationsOf(context);

  @override
  void dispose() { scroll.dispose(); super.dispose(); }

  void step(int by) => setState(() { forward = by > 0; page = (page + by) % places.length; });

  void pick(int i) {
    setState(() { forward = i >= page; page = i; });
    if (!scroll.hasClients || scroll.offset == 0) return;
    // The large view is above the cards on a phone.
    if (still) { scroll.jumpTo(0); }
    else { scroll.animateTo(0, duration: const Duration(milliseconds: 300), curve: Curves.easeOut); }
  }

  String seenText(int lot) {
    final t = parking.time(lot, 0);
    if (t == null) return parking.busy ? '조회 중' : '관측 자료 없음';
    return '${stamp(t)} 관측${parking.old(lot, 0) ? ' · 이전 자료입니다' : ''}';
  }

  String change(num later, num now, String unit) {
    final d = later.round() - now.round();
    return d == 0 ? '변화 없음' : '${fmt(d.abs())}$unit ${d < 0 ? '감소' : '증가'}';
  }

  String lotOutlook(int lot) {
    final seen = parking.time(lot, 0), now = parking.value(lot, 0);
    if (parking.forecasts[lot] == null) return parking.busy ? '예측 조회 중' : '예측 자료가 아직 없습니다';
    if (seen != null && now != null) {
      for (final r in parking.forecasts[lot]!) {
        if (r.date == seen.add(const Duration(hours: 3))) return '3시간 뒤 약 ${fmt(r.a)}대 · ${change(r.a, now, '대')}';
      }
    }
    return '';
  }

  /// Texts and bars of the large view.
  ({String title, String big, bool ready, String main, String time, String next, List<Bar> bars, num top}) detail(Place p) {
    final lot = p.lot;
    if (lot != null) {
      final value = parking.value(lot, 0);
      return (title: '${p.name} · 지금 주차 가능', ready: value != null,
        big: value == null ? (parking.busy ? '조회 중' : '자료 없음') : fmt(value),
        main: value == null ? '' : lot == 3 ? '총 785면 중 ${(value / 785 * 100).round()}% 비어 있음' : parkingLevel(lot, value).text,
        time: seenText(lot), next: lotOutlook(lot), bars: parkingBars(parking, lot), top: 0);
    }
    final one = subway.at(p.route, 1), three = subway.at(p.route, 3), target = subway.origin?.add(const Duration(hours: 1));
    return (title: '${p.name} · 1시간 뒤 하차 인원', ready: one != null,
      big: one == null ? subway.missing(p.route) : fmt(one.b),
      main: one == null ? '' : '승차 약 ${fmt(one.a)}명',
      time: one == null || target == null ? '예측 자료 없음' : '${stamp(target)} 예측',
      next: one == null || three == null ? '' : '3시간 뒤 하차 약 ${fmt(three.b)}명 · ${change(three.b, one.b, '명')}',
      bars: [for (int h = 1; h <= 6; h++)
        if (subway.at(p.route, h) case final r?) (hour: '${r.date.hour}시', value: r.b, now: h == 1)], top: 0);
  }

  Widget large(BuildContext context, bool wide) {
    final look = Look.of(context), place = places[page], d = detail(place);
    final text = Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
      FittedBox(fit: BoxFit.scaleDown, child: Text(d.title, style: TextStyle(fontSize: 18, color: look.soft))),
      SizedBox(height: wide ? 148 : 112, child: FittedBox(fit: BoxFit.scaleDown, alignment: Alignment.centerLeft, child: Text(d.big,
        style: TextStyle(fontSize: !d.ready ? 48 : (wide ? 128 : 96), height: 1.15, fontWeight: FontWeight.w800, color: look.accent)))),
      Text(d.main, style: TextStyle(fontSize: 18, color: look.text)),
      const SizedBox(height: 4),
      Text(d.time, style: TextStyle(fontSize: 12, color: look.soft)),
      Text(d.next, style: TextStyle(fontSize: 14, color: look.soft)),
      const SizedBox(height: 6),
      OutlinedButton(onPressed: () => widget.onDetail(place.point),
        style: OutlinedButton.styleFrom(foregroundColor: look.text, side: BorderSide(color: look.soft)), child: const Text('자세히 보기')),
    ]);
    final height = wide ? (MediaQuery.sizeOf(context).height - 420).clamp(200, 420).toDouble() : 130.0;
    // Same height for every place, so the cards below do not jump.
    final chart = SizedBox(height: height + 48, child: d.bars.length > 1
      ? Align(alignment: Alignment.bottomCenter, child: ForecastBars(bars: d.bars, top: d.top, height: height)) : null);
    return wide
      ? Row(crossAxisAlignment: CrossAxisAlignment.end, children: [SizedBox(width: 320, child: text), const SizedBox(width: 30), Expanded(child: chart)])
      : Column(crossAxisAlignment: CrossAxisAlignment.start, children: [SizedBox(width: double.infinity, child: text), const SizedBox(height: 12), chart]);
  }

  Widget pager(Look look) => Row(mainAxisAlignment: MainAxisAlignment.center, children: [
    IconButton(tooltip: '이전', onPressed: () => step(-1), icon: Icon(Icons.chevron_left, color: look.text)),
    for (int i = 0; i < places.length; i++) AnimatedContainer(
      duration: still ? Duration.zero : const Duration(milliseconds: 200),
      margin: const EdgeInsets.symmetric(horizontal: 4), width: i == page ? 22 : 8, height: 8,
      decoration: BoxDecoration(color: i == page ? look.accent : look.soft.withAlpha(110), borderRadius: BorderRadius.circular(4))),
    IconButton(tooltip: '다음', onPressed: () => step(1), icon: Icon(Icons.chevron_right, color: look.text)),
  ]);

  Widget tile(int i, Look look) {
    final p = places[i], lot = p.lot;
    final String big, small;
    if (lot != null) {
      final v = parking.value(lot, 0);
      big = v == null ? (parking.busy ? '조회 중' : '자료 없음') : '${fmt(v)}대';
      small = seenText(lot);
    } else {
      final r = subway.at(p.route, 1);
      big = r == null ? subway.missing(p.route) : '하차 ${fmt(r.b)}명';
      small = r == null ? '1시간 뒤' : '승차 ${fmt(r.a)}명 · 1시간 뒤';
    }
    final hue = lot == null ? SubwayPreview.hues[p.route] : const Color(0xff2563eb);
    return Semantics(selected: i == page, button: true, child: Material(
      color: look.night ? look.card.withAlpha(225) : look.card, clipBehavior: Clip.antiAlias,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16),
        side: BorderSide(color: i == page ? look.accent : look.fill, width: 2)),
      child: InkWell(onTap: () => pick(i), child: Padding(padding: const EdgeInsets.all(14), child: Column(
        crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Container(width: 10, height: 10, decoration: BoxDecoration(color: hue, shape: BoxShape.circle)),
            const SizedBox(width: 6),
            Flexible(child: Text(p.name, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 14, color: look.soft))),
          ]),
          FittedBox(fit: BoxFit.scaleDown, child: Text(big, style: TextStyle(fontSize: 25, fontWeight: FontWeight.bold, color: look.text))),
          Text(small, maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 12, color: look.soft)),
        ])))));
  }

  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return SingleChildScrollView(controller: scroll, padding: const EdgeInsets.all(18), child: Center(
      child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 1200), child: LayoutBuilder(builder: (context, c) {
        final columns = c.maxWidth >= 1000 ? 6 : c.maxWidth >= 560 ? 3 : 2;
        return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          GestureDetector(
            behavior: HitTestBehavior.opaque,
            onHorizontalDragDown: (d) => pressed = d.globalPosition.dx,
            onHorizontalDragEnd: (d) {
              // Direction from where the finger went down and up: a drag of 60 px, or a short quick flick.
              final moved = d.globalPosition.dx - pressed;
              if (moved.abs() >= 60 || (moved.abs() >= 20 && (d.primaryVelocity ?? 0).abs() > 200)) step(moved < 0 ? 1 : -1);
            },
            child: ClipRect(child: AnimatedSwitcher(
              duration: still ? Duration.zero : const Duration(milliseconds: 260),
              layoutBuilder: (now, before) => Stack(alignment: Alignment.topLeft, children: [...before, if (now != null) now]),
              transitionBuilder: (child, a) {
                final entering = child.key == ValueKey(page);
                return FadeTransition(opacity: a, child: SlideTransition(
                  position: Tween(begin: Offset((entering == forward) ? .25 : -.25, 0), end: Offset.zero).animate(a), child: child));
              },
              child: KeyedSubtree(key: ValueKey(page), child: large(context, c.maxWidth >= 760)),
            )),
          ),
          const SizedBox(height: 6),
          pager(look),
          const SizedBox(height: 10),
          Wrap(spacing: 12, runSpacing: 12, children: [
            for (int i = 0; i < places.length; i++)
              SizedBox(width: ((c.maxWidth - 12 * (columns - 1)) / columns).floorToDouble(), child: tile(i, look)),
          ]),
        ]);
      }))));
  }
}
