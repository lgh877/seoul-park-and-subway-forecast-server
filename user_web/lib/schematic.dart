import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart' show LatLng;

import 'data.dart';
import 'look.dart';

class Schematic extends StatelessWidget {
  const Schematic({super.key});
  @override
  Widget build(BuildContext context) => IgnorePointer(
    child: CustomPaint(
      size: Size.infinite,
      painter: SeoulPainter(MapCamera.of(context), Look.of(context).night),
    ),
  );
}

class SeoulPainter extends CustomPainter {
  final MapCamera camera;
  final bool night;
  SeoulPainter(this.camera, [this.night = false]);
  static const nightColors = {
    0xffeef2f6: 0xff111a2c, 0x55ffffff: 0x12ffffff, 0xffbfdbfe: 0xff16294a, 0xffaad2ff: 0xff1d3a68,
    0xffd1fae5: 0xff17352f, 0xffffffff: 0xff1b263c, 0xffcbd5e1: 0xff34415c, 0xff4986ce: 0xff8fb8f0, 0xff8594aa: 0xff93a2c0,
  };
  Color tone(int color) => Color(night ? nightColors[color] ?? color : color);
  @override
  void paint(Canvas c, Size size) {
    final s = math.pow(2, camera.zoom - 13).toDouble();
    Offset xy(double x, double y) => camera.latLngToScreenOffset(LatLng(y, x));
    c.drawColor(tone(0xffeef2f6), BlendMode.srcOver);
    final grid = Paint()
      ..color = tone(0x55ffffff)
      ..strokeWidth = 1.5;
    final base = xy(126.96, 37.51);
    c.save();
    c.translate(base.dx % 60, base.dy % 60);
    c.rotate(.32);
    final extent = size.longestSide * 2;
    final pitch = 60.0;
    for (
      double x = (-60.0 - extent) ~/ pitch * pitch;
      x < 60.0 + extent;
      x += pitch
    ) {
      if (x.abs() > 60.0 + extent) break;
      c.drawLine(Offset(x, -60.0 - extent), Offset(x, 60.0 + extent), grid);
      c.drawLine(Offset(-60.0 - extent, x), Offset(60.0 + extent, x), grid);
    }
    c.restore();
    void stroke(
      List<Offset> pts,
      int color,
      double width, {
      bool dash = false,
    }) {
      final paint = Paint()
        ..color = tone(color)
        ..strokeWidth = width
        ..strokeJoin = StrokeJoin.round
        ..strokeCap = StrokeCap.round
        ..style = PaintingStyle.stroke;
      final p = Path()..addPolygon(pts, false);
      if (!dash) {
        c.drawPath(p, paint);
        return;
      }
      for (final m in p.computeMetrics()) {
        final step = math.max(15.0, 6 * s);
        for (double i = 0; i < m.length; i += step) {
          c.drawPath(m.extractPath(i, i + step * .55), paint);
        }
      }
    }

    final river = [
      xy(126.84, 37.57),
      xy(126.9, 37.55),
      xy(126.923, 37.542),
      xy(126.95, 37.524),
      xy(126.966, 37.518),
      xy(126.98, 37.51),
      xy(126.995, 37.512),
      xy(127.017, 37.528),
      xy(127.04, 37.535),
      xy(127.1, 37.52),
    ];
    stroke(river, 0xffbfdbfe, 83 * s);
    stroke(river, 0xffaad2ff, 57 * s);
    c.drawPath(
      Path()..addPolygon([
        xy(126.906, 37.532),
        xy(126.917, 37.536),
        xy(126.945, 37.52),
        xy(126.932, 37.513),
        xy(126.918, 37.52),
      ], true),
      Paint()..color = tone(0xffd1fae5),
    );
    for (final road in [
      [xy(126.89, 37.497), xy(126.938, 37.534), xy(126.97, 37.558)],
      [
        xy(126.898, 37.543),
        xy(126.915, 37.515),
        xy(126.95, 37.506),
        xy(126.98, 37.49),
      ],
      [xy(126.92, 37.51), xy(126.924, 37.533), xy(126.936, 37.555)],
      [xy(126.932, 37.515), xy(126.966, 37.547)],
      [
        xy(126.945, 37.505),
        xy(126.987, 37.484),
        xy(127.028, 37.498),
        xy(127.08, 37.514),
      ],
      [xy(127.012, 37.48), xy(127.004, 37.502), xy(126.995, 37.529)],
      [
        xy(127.04, 37.478),
        xy(127.028, 37.498),
        xy(127.018, 37.521),
        xy(127.005, 37.548),
      ],
      [xy(126.97, 37.496), xy(127.018, 37.51), xy(127.07, 37.526)],
    ]) {
      stroke(road, 0xffffffff, 9);
      stroke(road, 0xffcbd5e1, 5);
    }
    stroke(
      [
        xy(126.88, 37.525),
        xy(126.915, 37.517),
        basePoint(1),
        xy(126.933, 37.529),
        xy(126.956, 37.547),
      ],
      0xff996cac,
      3,
      dash: true,
    );
    stroke(
      [
        xy(126.88, 37.545),
        basePoint(1),
        xy(126.945, 37.51),
        xy(127.01, 37.505),
        xy(127.05, 37.514),
      ],
      0xffbdb092,
      3,
      dash: true,
    );
    stroke(
      [
        xy(126.975, 37.49),
        xy(127.0079, 37.4919),
        basePoint(0),
        xy(127.07, 37.511),
      ],
      0xff00a84d,
      3,
      dash: true,
    );
    stroke(
      [xy(127.015, 37.528), basePoint(0), basePoint(4), xy(127.04, 37.465)],
      0xffd4003b,
      3,
      dash: true,
    );
    void label(String name, double x, double y, int color, double font) {
      final t = TextPainter(
        text: TextSpan(
          text: name,
          style: TextStyle(
            fontFamily: 'SeoulSans',
            fontSize: font,
            fontWeight: FontWeight.bold,
            color: tone(color),
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      t.paint(c, xy(x, y) - Offset(t.width / 2, t.height / 2));
    }

    label('한강', 126.963, 37.519, 0xff4986ce, 18);
    label('마포', 126.949, 37.546, 0xff8594aa, 15);
    label('영등포', 126.908, 37.506, 0xff8594aa, 14);
    label('강남구', 127.042, 37.506, 0xff8594aa, 15);
    if (s > .55) {
      label('용산구', 126.977, 37.535, 0xff8594aa, 15);
      label('서초구', 127.015, 37.484, 0xff8594aa, 15);
    }
  }

  Offset basePoint(int i) => camera.latLngToScreenOffset(points[i]);
  @override
  bool shouldRepaint(SeoulPainter old) => camera != old.camera || night != old.night;
}
