// 지도 중심 디자인: 지도 위의 대수 표시와 아래쪽 카드.
import 'package:flutter/material.dart';

import 'data.dart';
import 'look.dart';
import 'parking_comparison.dart';
import 'subway_preview.dart';

const navy = Color(0xff1f2a44);
const freeColor = Color(0xff1c7a4a), busyColor = Color(0xffb45f06), fullColor = Color(0xffb3261e);

const capacity = {1: 462, 3: 785};

/// Same limits as the detail dialog in forecast.dart. [night]: brighter text colours for the dark screen.
({String text, Color color}) parkingLevel(int lot, num? value, {bool night = false}) {
  if (value == null) return (text: '자료 없음', color: night ? Look.dark.soft : Look.day.soft);
  final ratio = value / capacity[lot]!;
  if (ratio >= .25) return (text: '여유', color: night ? const Color(0xff5fd394) : freeColor);
  if (ratio >= .1) return (text: '혼잡', color: night ? const Color(0xffffb454) : busyColor);
  return (text: '만차 임박', color: night ? const Color(0xffff8a80) : fullColor);
}

/// Parking marker: lot name and number in one pill, its tail on the exact place.
class ParkingPill extends StatelessWidget {
  final String name;
  final String? value;
  final Color color;
  final bool selected;
  const ParkingPill({super.key, required this.name, required this.value, required this.color, required this.selected});
  @override
  Widget build(BuildContext context) => Column(mainAxisSize: MainAxisSize.min, children: [
    Container(
      height: 40,
      padding: const EdgeInsets.symmetric(horizontal: 14),
      decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(20),
        border: Border.all(color: selected ? navy : Colors.white, width: 2)),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        Text(name, style: const TextStyle(color: Colors.white, fontSize: 13, fontWeight: FontWeight.bold)),
        if (value != null) ...[
          const SizedBox(width: 8),
          Text(value!, style: const TextStyle(color: Colors.white, fontSize: 18, height: 1.1, fontWeight: FontWeight.w800)),
        ],
      ]),
    ),
    CustomPaint(size: const Size(16, 11), painter: _Tail(color)),
  ]);
}

class _Tail extends CustomPainter {
  final Color color;
  const _Tail(this.color);
  @override
  void paint(Canvas canvas, Size size) => canvas.drawPath(
    Path()..moveTo(0, -1)..lineTo(size.width / 2, size.height)..lineTo(size.width, -1)..close(),
    Paint()..color = color);
  @override
  bool shouldRepaint(covariant _Tail old) => old.color != color;
}

class StationPill extends StatelessWidget {
  final String name;
  final bool strong;
  const StationPill({super.key, required this.name, required this.strong});
  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
      decoration: BoxDecoration(color: strong ? look.pick : look.card, borderRadius: BorderRadius.circular(16),
        border: Border.all(color: look.pick, width: 1.5)),
      child: Text(name, style: TextStyle(fontSize: 13, height: 1.3, fontWeight: FontWeight.bold, color: strong ? look.onPick : look.text)),
    );
  }
}

enum Screen { parking, subway, overview }

/// 주차장 / 지하철 / 전체 보기 전환 버튼.
class ModeSwitch extends StatelessWidget {
  final Screen view;
  final ValueChanged<Screen> onChanged;
  const ModeSwitch({super.key, required this.view, required this.onChanged});
  @override
  Widget build(BuildContext context) {
    final look = Look.of(context);
    return Padding(padding: const EdgeInsets.all(4), child: Row(mainAxisSize: MainAxisSize.min, children: [
      for (final v in Screen.values) Semantics(selected: view == v, button: true, child: Material(
        color: view == v ? look.pick : look.card, borderRadius: BorderRadius.circular(20),
        child: InkWell(borderRadius: BorderRadius.circular(20), onTap: () => onChanged(v), child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
          child: Text(const ['주차장', '지하철', '전체 보기'][v.index],
            style: TextStyle(fontSize: 14, fontWeight: FontWeight.bold, color: view == v ? look.onPick : look.text)),
        )),
      )),
    ]));
  }
}

class HourChips extends StatelessWidget {
  final int hour;
  final ValueChanged<int> onChanged;
  const HourChips({super.key, required this.hour, required this.onChanged});
  Widget chip(int h, Look look) => Material(
    color: h == hour ? look.pick : look.fill, borderRadius: BorderRadius.circular(12),
    child: InkWell(borderRadius: BorderRadius.circular(12), onTap: () => onChanged(h), child: Container(
      height: 40, alignment: Alignment.center, padding: const EdgeInsets.symmetric(horizontal: 10),
      child: Text(h == 0 ? '지금' : '$h시간 뒤', style: TextStyle(fontSize: 13, color: h == hour ? look.onPick : look.text,
        fontWeight: h == hour ? FontWeight.bold : FontWeight.normal)),
    )),
  );
  @override
  Widget build(BuildContext context) => LayoutBuilder(builder: (_, c) => c.maxWidth >= 560
    ? Row(children: [for (int h = 0; h <= 6; h++) ...[if (h > 0) const SizedBox(width: 8), Expanded(child: chip(h, Look.of(context)))]])
    : SizedBox(height: 40, child: ListView.separated(scrollDirection: Axis.horizontal, itemCount: 7,
        separatorBuilder: (_, __) => const SizedBox(width: 6),
        itemBuilder: (_, h) => SizedBox(width: h == 0 ? 60 : 82, child: chip(h, Look.of(context))))));
}

class ParkingSheet extends StatelessWidget {
  final ParkingComparisonData data;
  final int hour;
  final ValueChanged<int> onHour, onDetail;
  const ParkingSheet({super.key, required this.data, required this.hour, required this.onHour, required this.onDetail});

  Widget lot(int n, bool wide, Look look) {
    final value = data.value(n, hour);
    final level = parkingLevel(n, value, night: look.night);
    final time = data.time(n, hour);
    final old = value != null && data.old(n, hour);
    final name = Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
      Text('$n주차장', style: TextStyle(fontSize: 17, fontWeight: FontWeight.bold, color: look.text)),
      Text(time == null ? (hour == 0 ? '관측 없음' : '예측 없음') : '${stamp(time)} ${hour == 0 ? '관측' : '예측'}',
        style: TextStyle(fontSize: 12, color: look.soft)),
      if (old) Text(hour == 0 ? '이전 자료입니다' : '이전 예측입니다',
        style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: look.night ? const Color(0xffffb454) : busyColor)),
    ]);
    final number = Column(crossAxisAlignment: wide ? CrossAxisAlignment.end : CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
      value == null
        ? Text(data.busy ? '조회 중' : '자료 없음', style: TextStyle(fontSize: 18, height: 1.6, color: look.soft))
        : Text.rich(TextSpan(children: [
            if (hour > 0) const TextSpan(text: '약 ', style: TextStyle(fontSize: 16)),
            TextSpan(text: fmt(value), style: const TextStyle(fontSize: 36, height: 1.1, fontWeight: FontWeight.w800)),
            const TextSpan(text: '대', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
          ]), style: TextStyle(color: level.color)),
      if (value != null) Text(level.text, style: TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: level.color)),
    ]);
    return Tooltip(message: '$n주차장 상세 보기', child: InkWell(
      borderRadius: BorderRadius.circular(12), onTap: () => onDetail(n),
      child: Padding(padding: const EdgeInsets.all(8), child: wide
        ? Row(children: [Expanded(child: name), number, Icon(Icons.chevron_right, color: look.soft)])
        : Column(crossAxisAlignment: CrossAxisAlignment.start, children: [name, const SizedBox(height: 4), number])),
    ));
  }

  @override
  Widget build(BuildContext context) => LayoutBuilder(builder: (_, c) => Column(mainAxisSize: MainAxisSize.min, children: [
    HourChips(hour: hour, onChanged: onHour),
    const SizedBox(height: 8),
    Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Expanded(child: lot(1, c.maxWidth >= 560, Look.of(context))), const SizedBox(width: 12), Expanded(child: lot(3, c.maxWidth >= 560, Look.of(context))),
    ]),
  ]));
}

class SubwaySheet extends StatelessWidget {
  final SubwayPreview data;
  final int hour;
  final ValueChanged<int> onHour;
  final void Function(int point) onDetail;
  const SubwaySheet({super.key, required this.data, required this.hour, required this.onHour, required this.onDetail});

  static const order = [(1, '여의도', 1), (2, '여의도', 1), (0, '강남', 0), (3, '강남', 4)];

  Widget tile((int, String, int) t, Look look) {
    final row = data.at(t.$1, hour);
    Widget count(String k, num v) => Text.rich(TextSpan(children: [
      TextSpan(text: '$k ', style: TextStyle(fontSize: 12, color: look.soft)),
      TextSpan(text: '약 ${fmt(v)}명', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: look.text)),
    ]));
    return InkWell(borderRadius: BorderRadius.circular(12), onTap: () => onDetail(t.$3), child: Padding(
      padding: const EdgeInsets.all(8), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Container(width: 10, height: 10, decoration: BoxDecoration(color: SubwayPreview.hues[t.$1], shape: BoxShape.circle)),
          const SizedBox(width: 6),
          Flexible(child: Text('${t.$2} ${SubwayPreview.titles[t.$1]}', overflow: TextOverflow.ellipsis,
            style: TextStyle(fontSize: 14, fontWeight: FontWeight.bold, color: look.text))),
        ]),
        const SizedBox(height: 4),
        if (row == null) Text(data.missing(t.$1), style: TextStyle(fontSize: 14, height: 1.6, color: look.soft))
        else ...[count('승차', row.a), count('하차', row.b)],
      ])));
  }

  @override
  Widget build(BuildContext context) {
    final target = data.origin?.add(Duration(hours: hour));
    return LayoutBuilder(builder: (_, c) => Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
      Padding(
        padding: const EdgeInsets.symmetric(horizontal: 8),
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Row(children: [
            const Text('예측 시간', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
            const Spacer(),
            Text('$hour시간 뒤', style: TextStyle(fontSize: 14, fontWeight: FontWeight.bold,
              color: Look.of(context).text)),
          ]),
          Row(children: [
            const Text('1h', style: TextStyle(fontSize: 11)),
            Expanded(child: Slider(
              value: hour.clamp(1, 48).toDouble(),
              min: 1,
              max: 48,
              divisions: 47,
              label: '$hour시간 뒤',
              semanticFormatterCallback: (value) => '${value.round()}시간 뒤',
              onChanged: (value) => onHour(value.round()),
            )),
            const Text('48h', style: TextStyle(fontSize: 11)),
          ]),
        ]),
      ),
      if (target != null) Padding(padding: const EdgeInsets.fromLTRB(8, 6, 8, 0),
        child: Text('${stamp(target)} 예측', style: TextStyle(fontSize: 12, color: Look.of(context).soft))),
      Wrap(children: [for (final t in order) SizedBox(width: c.maxWidth / (c.maxWidth >= 640 ? 4 : 2), child: tile(t, Look.of(context)))]),
    ]));
  }
}
