import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';

import 'data.dart';

const levels = [Color(0xff00a67c), Color(0xfff59e0b), Color(0xffe73350)];
Color level(num? v) => v == null
    ? const Color(0xff94a3b8)
    : levels[v < 1000
          ? 0
          : v < 2500
          ? 1
          : 2];

class Traffic extends StatelessWidget {
  final List<Road> roads;
  final Map<String, num?> values;
  const Traffic(this.roads, this.values, {super.key});
  @override
  Widget build(BuildContext context) {
    final camera = MapCamera.of(context);
    final animate =
        camera.zoom >= 14 &&
        !MediaQuery.disableAnimationsOf(context) &&
        values.values.any((v) => (v ?? 0) > 0);
    return IgnorePointer(
      child: RepaintBoundary(
        child: TweenAnimationBuilder<double>(
          key: ValueKey(animate),
          tween: Tween(begin: 0, end: 1),
          duration: const Duration(milliseconds: 250),
          builder: (_, v, child) => Opacity(opacity: v, child: child),
          child: Motion(camera, roads, values, animate),
        ),
      ),
    );
  }
}

class Motion extends StatefulWidget {
  final MapCamera camera;
  final List<Road> roads;
  final Map<String, num?> values;
  final bool animate;
  const Motion(this.camera, this.roads, this.values, this.animate, {super.key});
  @override
  State<Motion> createState() => _MotionState();
}

class _MotionState extends State<Motion> with SingleTickerProviderStateMixin {
  late final clock = AnimationController(
    vsync: this,
    duration: const Duration(seconds: 10),
  );
  @override
  void initState() {
    super.initState();
    if (widget.animate) clock.repeat();
  }

  @override
  void dispose() {
    clock.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => CustomPaint(
    size: Size.infinite,
    painter: FlowPainter(widget.camera, widget.roads, widget.values, clock,
      casing: Theme.of(context).brightness == Brightness.dark ? const Color(0xff0e1524) : Colors.white),
  );
}

class FlowPainter extends CustomPainter {
  final MapCamera camera;
  final List<Road> roads;
  final Map<String, num?> values;
  final Animation<double> clock;
  final Color casing;
  FlowPainter(this.camera, this.roads, this.values, this.clock, {this.casing = Colors.white})
    : super(repaint: clock);
  static final car = TextPainter(
    text: const TextSpan(
      text: '🚗',
      style: TextStyle(fontFamily: 'TrafficEmoji', fontSize: 19),
    ),
    textDirection: TextDirection.ltr,
  )..layout();
  @override
  void paint(Canvas c, Size size) {
    final large = camera.zoom >= 14;
    final gap = large ? 10.0 : 3.4;
    for (final r in roads) {
      for (final d in r.dirs) {
        final path = r.route(d);
        final a = camera.latLngToScreenOffset(path.first),
            b = camera.latLngToScreenOffset(path.last);
        final delta = b - a;
        if (delta.distance < 1 ||
            !Rect.fromPoints(a, b).inflate(24).overlaps(Offset.zero & size))
          continue;
        final shift = Offset(-delta.dy, delta.dx) / delta.distance * gap;
        final v = values['${r.id}_$d'];
        final width = (large ? 5.0 : 2.6) + density(v) * (large ? 0.35 : .18);
        void line(Color color, double w) => c.drawLine(
          a + shift,
          b + shift,
          Paint()
            ..strokeCap = StrokeCap.round
            ..strokeWidth = w
            ..color = color,
        );
        line(casing, width + 4);
        line(
          Color(
            int.parse(r.info['stroke'].substring(1), radix: 16) + 0xff000000,
          ),
          width + 2,
        );
        line(level(v), width);
        c.save();
        c.translate(a.dx + shift.dx, a.dy + shift.dy);
        c.rotate(delta.direction);
        if (large && clock.status != AnimationStatus.dismissed) {
          final count = math.min(density(v), (delta.distance / 24).floor());
          for (int i = 0; i < count; i++) {
            final x = delta.distance * ((clock.value + i / count) % 1);
            c.save();
            c.translate(x, 0);
            c.scale(-1, 1);
            car.paint(c, Offset(-car.width / 2, -car.height / 2));
            c.restore();
          }
        } else if (delta.distance > 32) {
          c.translate(delta.distance * .58, 0);
          c.drawPath(
            Path()
              ..moveTo(-3, -3)
              ..lineTo(3, 0)
              ..lineTo(-3, 3),
            Paint()
              ..color = Colors.white
              ..style = PaintingStyle.stroke
              ..strokeWidth = 1.8,
          );
        }
        c.restore();
      }
    }
  }

  @override
  bool shouldRepaint(FlowPainter old) => true;
}
