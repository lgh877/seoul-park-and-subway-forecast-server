import 'dart:async';
import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:flutter/scheduler.dart';
import 'data.dart';
import 'look.dart';

class ParkingComparisonData {
  final observations = <int, ParkingObservation>{};
  final forecasts = <int, List<Reading>>{};
  final stale = <int, bool>{};
  final errors = <String>{};
  final _pending = <String>{};
  bool get busy => _pending.isNotEmpty;
  Future<void> refresh(VoidCallback changed, {bool includeForecasts = true}) async {
    Future<void> load(int lot, bool current) async {
      final key = '$lot/$current';
      if (!_pending.add(key)) return;
      changed();
      try {
        if (current) {
          observations[lot] = await currentParking(lot);
        } else {
          final json = await request('/api/predict/yeouido_parking$lot');
          forecasts[lot] = parseParking(json, lot);
          stale[lot] = json['stale'] == true;
        }
        errors.remove(key);
      } catch (_) {
        errors.add(key);
      } finally {
        _pending.remove(key);
        changed();
      }
    }
    await Future.wait([for (final lot in [1, 3]) ...[load(lot, true), if (includeForecasts) load(lot, false)]]);
  }
  num? value(int lot, int hour) => hour == 0 ? observations[lot]?.spaces : forecasts[lot]?[hour - 1].a;
  DateTime? time(int lot, int hour) => hour == 0 ? observations[lot]?.time : forecasts[lot]?[hour - 1].date;
  bool old(int lot, int hour) => errors.contains('$lot/${hour == 0}') ||
      (hour == 0 ? observations[lot]?.stale == true : stale[lot] == true ||
        (forecasts[lot] != null && DateTime.now().toUtc().add(const Duration(hours: 9)).difference(forecasts[lot]!.first.date.subtract(const Duration(hours: 1))) >= const Duration(hours: 1)));
  String label(int lot, int hour) {
    final v = value(lot, hour);
    if (v == null) return busy ? '조회 중' : '자료 없음';
    return '${hour == 0 ? '' : '약 '}${fmt(v)}대${old(lot, hour) ? ' *' : ''}';
  }
}

class ParkingTimeDial extends StatefulWidget {
  final int hour, minHour, maxHour;
  final ValueChanged<int> onChanged;
  const ParkingTimeDial({super.key, required this.hour, this.minHour = 0, this.maxHour = 6, required this.onChanged});
  @override State<ParkingTimeDial> createState() => _ParkingTimeDialState();
}
class _ParkingTimeDialState extends State<ParkingTimeDial> with SingleTickerProviderStateMixin {
  late double position = widget.hour.toDouble();
  late final Ticker ticker;
  @override void initState() {
    super.initState();
    ticker = createTicker(tick);
  }
  double velocity = 0;
  double? target;
  Duration previous = Duration.zero;
  static const extent = 82.0;
  void update(double p) {
    setState(() => position = p.clamp(widget.minHour.toDouble(), widget.maxHour.toDouble()).toDouble());
    final h = position.round();
    if (h != widget.hour) widget.onChanged(h);
  }
  void stop() { ticker.stop(); velocity = 0; target = null; previous = Duration.zero; }
  void start(double speed, {double? snap}) {
    stop(); velocity = speed.clamp(-12.0, 12.0).toDouble(); target = snap;
    if (MediaQuery.disableAnimationsOf(context)) { update(snap ?? position.roundToDouble()); return; }
    ticker.start();
  }
  void tick(Duration elapsed) {
    final dt = math.min(.05, (elapsed - previous).inMicroseconds / 1000000);
    previous = elapsed;
    if (target != null) {
      final diff = target! - position;
      if (diff.abs() < .005) { final end = target!; stop(); update(end); }
      else { update(position + diff * (1 - math.exp(-18 * dt))); }
      return;
    }
    final next = position + velocity * dt;
    final speed = math.max(0.0, velocity.abs() * math.exp(-math.ln2 * dt) - .15 * dt);
    velocity = velocity.sign * speed;
    update(next);
    if (next <= widget.minHour || next >= widget.maxHour || speed < .12) { velocity = 0; target = position.roundToDouble(); }
  }
  @override void dispose() { ticker.dispose(); super.dispose(); }
  @override Widget build(BuildContext context) => Row(children: [
    const Padding(padding: EdgeInsets.symmetric(horizontal: 6), child: Text('예측 시간', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold))),
    IconButton(tooltip: '이전 시간', onPressed: widget.hour > widget.minHour ? () => start(0, snap: (widget.hour - 1).toDouble()) : null, icon: const Icon(Icons.chevron_left), constraints: const BoxConstraints(minWidth: 28, minHeight: 40), padding: EdgeInsets.zero),
    Expanded(child: Listener(onPointerDown: (_) => stop(), child: GestureDetector(
      behavior: HitTestBehavior.opaque,
      onHorizontalDragUpdate: (d) => update(position - d.delta.dx / extent),
      onHorizontalDragEnd: (d) => start(-(d.primaryVelocity ?? 0) / extent),
      onHorizontalDragCancel: () => start(0, snap: position.roundToDouble()),
      child: LayoutBuilder(builder: (context, c) => ClipRect(child: SizedBox(height: 46, child: Stack(children: [
        for (int h = widget.minHour; h <= widget.maxHour; h++) Positioned(
          left: c.maxWidth / 2 + (h - position) * extent - extent / 2,
          width: extent, top: 3, bottom: 3,
          child: Padding(padding: const EdgeInsets.symmetric(horizontal: 3), child: Material(
            color: h == position.round() ? Look.of(context).pick : Look.of(context).fill,
            borderRadius: BorderRadius.circular(12),
            child: InkWell(borderRadius: BorderRadius.circular(12), onTap: () => start(0, snap: h.toDouble()),
              child: Center(child: Text(h == 0 ? '현재' : '$h시간 뒤', style: TextStyle(fontSize: 12, color: h == position.round() ? Look.of(context).onPick : Look.of(context).text))),
            ),
          )),
        ),
      ])))),
    ))),
    IconButton(tooltip: '다음 시간', onPressed: widget.hour < widget.maxHour ? () => start(0, snap: (widget.hour + 1).toDouble()) : null, icon: const Icon(Icons.chevron_right), constraints: const BoxConstraints(minWidth: 28, minHeight: 40), padding: EdgeInsets.zero),
  ]);
}

class ParkingComparisonPanel extends StatelessWidget {
  final ParkingComparisonData data;
  final int hour;
  final bool folded;
  final VoidCallback onFold, onClose;
  final ValueChanged<int> onDetail;
  const ParkingComparisonPanel({super.key, required this.data, required this.hour, required this.folded, required this.onFold, required this.onClose, required this.onDetail});
  @override Widget build(BuildContext context) => Column(mainAxisSize: MainAxisSize.min, children: [
    GestureDetector(behavior: HitTestBehavior.opaque,
      onVerticalDragEnd: (d) { if ((d.primaryVelocity ?? 0) > 100 && !folded || (d.primaryVelocity ?? 0) < -100 && folded) onFold(); },
      child: Row(children: [const SizedBox(width: 12), const Expanded(child: Text('주차장 비교', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold))), IconButton(onPressed: onFold, tooltip: '비교 창 접기/펼치기', icon: Icon(folded ? Icons.expand_less : Icons.expand_more)), IconButton(onPressed: onClose, tooltip: '비교 종료', icon: const Icon(Icons.close))]),
    ),
    if (!folded) Flexible(child: ListView(shrinkWrap: true, padding: const EdgeInsets.fromLTRB(8, 0, 8, 8), children: [
      if (data.busy) const LinearProgressIndicator(),
      for (final lot in [1, 3]) Card(child: Padding(padding: const EdgeInsets.all(10), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('여의도 $lot주차장', style: const TextStyle(fontWeight: FontWeight.bold)),
        Text(data.time(lot, hour) == null ? '기준 시각 없음' : '${stamp(data.time(lot, hour)!)} ${hour == 0 ? '관측' : '예측 대상'}${data.old(lot, hour) ? ' · 이전 자료/갱신 실패' : ''}', style: const TextStyle(fontSize: 11)),
        Row(children: [Expanded(child: Text(data.label(lot, hour), style: const TextStyle(fontSize: 20, color: Color(0xff2563eb), fontWeight: FontWeight.bold))), Text(lot == 3 ? '총 785면' : '총 462면')]),
        if (data.value(lot, hour) != null) ...[
          LinearProgressIndicator(value: (data.value(lot, hour)! / (lot == 3 ? 785 : 462)).clamp(0.0, 1.0).toDouble()),
          Text('주차 가능 비율 ${(data.value(lot, hour)! / (lot == 3 ? 785 : 462) * 100).round()}%'),
        ],
        SizedBox(width: double.infinity, child: OutlinedButton(onPressed: () => onDetail(lot), child: const Text('상세 보기'))),
      ]))),
    ])),
  ]);
}

class ParkingPinPainter extends CustomPainter {
  final Color color;
  const ParkingPinPainter(this.color);
  @override
  void paint(Canvas canvas, Size size) {
    final x = size.width / 2;
    final y = size.height;
    final path = Path()..moveTo(x, 1)
      ..cubicTo(9, 1, 1, 11, 1, 23)
      ..cubicTo(1, 36, x, y - 1, x, y - 1)
      ..cubicTo(x, y - 1, size.width - 1, 36, size.width - 1, 23)
      ..cubicTo(size.width - 1, 11, size.width - 9, 1, x, 1)
      ..close();
    canvas.drawPath(path, Paint()..color = color);
    canvas.drawPath(path, Paint()..color = Colors.white ..style = PaintingStyle.stroke ..strokeWidth = 2);
  }
  @override
  bool shouldRepaint(covariant ParkingPinPainter oldDelegate) => color != oldDelegate.color;
}
