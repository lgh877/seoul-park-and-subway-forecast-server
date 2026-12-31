// 야간 화면의 날씨 효과. 날씨를 모르면 아무것도 그리지 않습니다.
import 'dart:math' as math;

import 'package:flutter/material.dart';

enum Sky { clear, cloud, fog, rain, snow }

const skyNames = {Sky.clear: '맑음', Sky.cloud: '흐림', Sky.fog: '안개', Sky.rain: '비', Sky.snow: '눈'};
const skyIcons = {Sky.clear: Icons.nightlight_round, Sky.cloud: Icons.cloud, Sky.fog: Icons.foggy,
  Sky.rain: Icons.water_drop, Sky.snow: Icons.ac_unit};

/// WMO weather code → effect. Unknown codes give no effect.
Sky? skyOf(int code) => switch (code) {
  0 || 1 => Sky.clear,
  2 || 3 => Sky.cloud,
  45 || 48 => Sky.fog,
  >= 51 && <= 67 || >= 80 && <= 82 || >= 95 && <= 99 => Sky.rain,
  >= 71 && <= 77 || 85 || 86 => Sky.snow,
  _ => null,
};

class NightWeather {
  final Sky sky;
  final double? temperature;
  final bool sample;
  const NightWeather(this.sky, this.temperature, {this.sample = false});

  /// Null for a missing, unknown or older than two hours reading.
  static NightWeather? parse(Map<String, dynamic> json, DateTime korea) {
    final code = json['code'], time = DateTime.tryParse('${json['time']}');
    if (code is! int || time == null) return null;
    final at = DateTime.utc(time.year, time.month, time.day, time.hour, time.minute);
    if (korea.difference(at).inMinutes.abs() > 120) return null;
    final sky = skyOf(code), t = json['temperature'];
    return sky == null ? null : NightWeather(sky, t is num ? t.toDouble() : null);
  }

  String get label => '${skyNames[sky]}${temperature == null ? '' : ' ${temperature!.round()}°'}${sample ? ' (예시)' : ''}';
}

class NightSky extends StatefulWidget {
  final Sky sky;
  const NightSky(this.sky, {super.key});
  @override
  State<NightSky> createState() => _NightSkyState();
}

class _NightSkyState extends State<NightSky> with SingleTickerProviderStateMixin {
  late final motion = AnimationController(vsync: this, duration: const Duration(seconds: 60));
  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (MediaQuery.disableAnimationsOf(context)) {
      motion.stop();
    } else if (!motion.isAnimating) {
      motion.repeat();
    }
  }
  @override
  void dispose() { motion.dispose(); super.dispose(); }
  @override
  Widget build(BuildContext context) => IgnorePointer(child: ExcludeSemantics(child: RepaintBoundary(
    child: CustomPaint(size: Size.infinite, painter: SkyPainter(widget.sky, motion)))));
}

class SkyPainter extends CustomPainter {
  final Sky sky;
  final Animation<double> motion;
  SkyPainter(this.sky, this.motion) : super(repaint: motion);
  // Fixed positions; every speed is a whole number of rounds so the 60 s loop has no jump.
  static final _dots = () {
    final r = math.Random(7);
    return [for (int i = 0; i < 130; i++) (x: r.nextDouble(), y: r.nextDouble(), z: r.nextDouble(), p: r.nextDouble())];
  }();

  @override
  void paint(Canvas c, Size s) {
    final t = motion.value;
    // Fewer drops on a phone, so the density stays the same.
    final count = (s.width * s.height / 7000).clamp(30, _dots.length).toInt();
    final paint = Paint();
    switch (sky) {
      case Sky.clear:
        for (final d in _dots.take(count)) {
          final glow = .5 + .5 * math.sin(2 * math.pi * (t * (8 + (d.z * 8).floor()) + d.p));
          paint.color = Color.fromRGBO(255, 244, 214, .2 + .5 * glow);
          c.drawCircle(Offset(d.x * s.width, d.y * s.height), .8 + d.z * 1.3, paint);
        }
      case Sky.rain:
        paint..strokeWidth = 1.3..strokeCap = StrokeCap.round;
        for (final d in _dots.take(count)) {
          final y = (d.y + t * (45 + (d.z * 25).floor())) % 1 * (s.height + 40) - 20;
          final x = d.x * (s.width + 60) - y * .12 + 30, len = 12 + d.z * 12;
          paint.color = Color.fromRGBO(170, 205, 255, .22 + .22 * d.z);
          c.drawLine(Offset(x, y), Offset(x - len * .12, y + len), paint);
        }
      case Sky.snow:
        for (final d in _dots.take(count)) {
          final y = (d.y + t * (4 + (d.z * 5).floor())) % 1 * (s.height + 20) - 10;
          final x = d.x * s.width + 16 * math.sin(2 * math.pi * (t * 6 + d.p));
          paint.color = Color.fromRGBO(255, 255, 255, .35 + .4 * d.z);
          c.drawCircle(Offset(x, y), 1.3 + d.z * 2.2, paint);
        }
      case Sky.cloud || Sky.fog:
        final fog = sky == Sky.fog;
        for (final d in _dots.take(fog ? 9 : 7)) {
          final w = s.shortestSide * (fog ? 1.1 : .6) * (.7 + d.z * .6), h = w * (fog ? .28 : .36);
          final x = (d.x + t) % 1 * (s.width + 2 * w) - w;
          final y = d.y * s.height * (fog ? 1 : .75);
          final box = Rect.fromCenter(center: Offset(x, y), width: w, height: h);
          // Soft edge from a gradient, much cheaper than a blur on every frame.
          c.save();
          c.translate(x, y);
          c.scale(1, h / w);
          c.translate(-x, -y);
          final round = Rect.fromCircle(center: box.center, radius: w / 2);
          c.drawCircle(box.center, w / 2, Paint()..shader = RadialGradient(colors: [
            Color.fromRGBO(200, 214, 240, fog ? .20 : .26), const Color.fromRGBO(200, 214, 240, 0)]).createShader(round));
          c.restore();
        }
    }
  }
  @override
  bool shouldRepaint(SkyPainter old) => old.sky != sky;
}
