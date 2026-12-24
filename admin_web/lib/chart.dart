import 'dart:math' as math;

import 'package:flutter/material.dart';

import 'data.dart';

const blue = Color(0xff2563eb),
    ink = Color(0xff111827),
    green = Color(0xff059669);
const bold = TextStyle(fontWeight: FontWeight.bold, color: ink);

class Chart extends StatelessWidget {
  final List<Reading> rows;
  final String first;
  final String? second;
  const Chart(this.rows, this.first, this.second, {super.key});
  @override
  Widget build(BuildContext context) => Column(
    children: [
      Wrap(
        spacing: 16,
        children: [
          Text('● $first', style: const TextStyle(color: blue)),
          if (second != null)
            Text('● $second', style: const TextStyle(color: green)),
        ],
      ),
      SizedBox(
        height: 186,
        width: double.infinity,
        child: CustomPaint(painter: Plot(rows, second != null)),
      ),
    ],
  );
}

class Plot extends CustomPainter {
  final List<Reading> rows;
  final bool both;
  Plot(this.rows, this.both);
  @override
  void paint(Canvas c, Size s) {
    final max = rows.fold<num>(1, (a, r) => math.max(a, math.max(r.a, r.b)));
    void label(String t, double x, double y) {
      final tp = TextPainter(
        text: TextSpan(
          text: t,
          style: const TextStyle(color: Color(0xff64748b), fontSize: 10),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      tp.paint(
        c,
        Offset(x.clamp(0, math.max(0, s.width - tp.width)).toDouble(), y),
      );
    }

    final w = s.width - 62, h = s.height - 40;
    for (int i = 0; i <= 4; i++) {
      final y = 10 + h * i / 4;
      label(fmt(max * (4 - i) / 4), 0, y - 6);
      c.drawLine(
        Offset(42, y),
        Offset(s.width, y),
        Paint()..color = Colors.black12,
      );
    }
    for (int j = 0; j < (both ? 2 : 1); j++) {
      final p = Paint()
        ..color = j == 0 ? blue : green
        ..strokeWidth = 2;
      Offset? last;
      for (int i = 0; i < rows.length; i++) {
        final r = rows[i];
        final x = 44 + w * (rows.length == 1 ? 0.5 : i / (rows.length - 1));
        final o = Offset(x, 10 + h * (1 - (j == 0 ? r.a : r.b) / max));
        if (last != null) c.drawLine(last, o, p);
        if (rows.length < 25) c.drawCircle(o, 3, p);
        if (j == 0 && i % math.max(1, (rows.length / 4).ceil()) == 0)
          label('${r.date.day}일 ${r.date.hour}시', x - 18, h + 17);
        last = o;
      }
    }
  }

  @override
  bool shouldRepaint(Plot old) => true;
}
