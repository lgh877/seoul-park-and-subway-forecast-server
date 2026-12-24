import 'dart:math' as math;

import 'package:flutter/material.dart';

import 'data.dart';

const blue = Color(0xff2563eb),
    ink = Color(0xff111827),
    green = Color(0xff059669);
const bold = TextStyle(fontWeight: FontWeight.bold, color: ink);

class Forecast extends StatefulWidget {
  final int p, line;
  final ValueChanged<int> focus;
  const Forecast(this.p, this.line, this.focus, {super.key});
  @override
  State<Forecast> createState() => _ForecastState();
}

class _ForecastState extends State<Forecast> {
  int get p => widget.p;
  bool get park => p >= 2;
  int available = 48;
  int get limit => park ? 6 : available;
  late int line = widget.line, end = math.min(12, limit);
  int mode = 0, start = 1, hour = 3;
  final cache = <String, Future<List<Reading>>>{};
  late Future<List<Reading>> data = fetch();
  Future<List<Reading>> fetch() async {
    if (park) return parking(p);
    Future<List<Reading>> one(int i) =>
        cache.putIfAbsent(ids[p][i], () => predict(ids[p][i]));
    if (line < 2) return one(line);
    final pair = await Future.wait([one(0), one(1)]);
    final rows = combine(pair.first, pair.last);
    if (mounted && line == 2 && rows.length != available) {
      setState(() {
        available = rows.length;
        start = math.min(start, available);
        end = math.min(end, available);
        hour = math.min(hour, available);
      });
    }
    return rows;
  }

  void jump(int i) {
    setState(() {
      line = i;
      available = 48;
      data = fetch();
    });
    widget.focus(i);
  }

  Widget slides(int i, int count, ValueChanged<int> change, Widget child) {
    void go(int n) {
      if (n >= 0 && n < count) change(n);
    }

    return GestureDetector(
      onHorizontalDragEnd: (e) {
        if (e.primaryVelocity != 0) go(i + (e.primaryVelocity! < 0 ? 1 : -1));
      },
      behavior: HitTestBehavior.opaque,
      child: Column(
        children: [
          Row(
            children: [
              if (count > 1)
                IconButton(
                  onPressed: i > 0 ? () => go(i - 1) : null,
                  icon: const Icon(Icons.arrow_left),
                ),
              Expanded(
                child: Center(
                  child: FittedBox(fit: BoxFit.scaleDown, child: child),
                ),
              ),
              if (count > 1)
                IconButton(
                  onPressed: i < count - 1 ? () => go(i + 1) : null,
                  icon: const Icon(Icons.arrow_right),
                ),
            ],
          ),
          if (count > 1)
            Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                for (int j = 0; j < count; j++)
                  InkWell(
                    onTap: () => go(j),
                    child: Padding(
                      padding: const EdgeInsets.all(6),
                      child: Container(
                        width: j == i ? 18 : 7,
                        height: 7,
                        decoration: BoxDecoration(
                          color: j == i ? blue : Colors.black12,
                          borderRadius: BorderRadius.circular(9),
                        ),
                      ),
                    ),
                  ),
              ],
            ),
        ],
      ),
    );
  }

  Widget pick(int v, ValueChanged<int> change) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 8),
    decoration: BoxDecoration(
      color: const Color(0xffeff6ff),
      borderRadius: BorderRadius.circular(9),
    ),
    child: DropdownButton<int>(
      value: v,
      underline: const SizedBox(),
      style: const TextStyle(
        fontSize: 17,
        fontFamily: 'SeoulSans',
        color: blue,
        fontWeight: FontWeight.bold,
      ),
      items: [
        for (int j = 1; j <= limit; j++)
          DropdownMenuItem(value: j, child: Text('$j')),
      ],
      onChanged: (n) => setState(() => change(n!)),
    ),
  );
  Widget metric(String label, num value, Color color) => Expanded(
    child: Column(
      children: [
        Text(label, style: bold),
        FittedBox(
          child: Text(
            '${fmt(value)}${park ? "대" : "명"}',
            style: TextStyle(
              fontSize: 26,
              fontWeight: FontWeight.w900,
              color: color,
            ),
          ),
        ),
      ],
    ),
  );
  Widget results(List<Reading> rows) {
    final row = rows[hour - 1];
    final slice = rows.sublist(start - 1, end);
    final cap = p == 2 ? 462 : 792;
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: const Color(0xfff4f7fc),
        borderRadius: BorderRadius.circular(15),
      ),
      child: Column(
        children: [
          Text(
            mode == 0
                ? '${stamp(row.date)}  ·  한국시간'
                : '${stamp(slice.first.date)} ~ ${stamp(slice.last.date)}',
            style: bold,
          ),
          const SizedBox(height: 14),
          if (mode == 0) ...[
            Row(
              children: [
                metric(park ? '주차 가능' : '승차', row.a, blue),
                if (!park) metric('하차', row.b, green),
              ],
            ),
            const SizedBox(height: 10),
            Text(
              park
                  ? '총 $cap면  ·  ${row.a / cap >= .25
                        ? "여유"
                        : row.a / cap >= .1
                        ? "혼잡"
                        : "만차 임박"}'
                  : '승하차 합계  ${fmt(row.a + row.b)}명',
            ),
          ] else ...[
            Chart(slice, park ? '주차 가능' : '승차', park ? null : '하차'),
            ExpansionTile(
              title: const Text('시간별 수치'),
              children: [
                for (final r in slice)
                  Text(
                    '${stamp(r.date)}   ${fmt(r.a)}${park ? "대" : "명  /  ${fmt(r.b)}명"}',
                  ),
              ],
            ),
          ],
          if (!park)
            Text(
              line == 2 && limit < 48
                  ? '공통 예측 시작  ${stamp(rows.first.date)}'
                  : '모델 기준  ${stamp(rows.first.date.subtract(const Duration(hours: 1)))}',
              style: const TextStyle(fontSize: 12, color: Colors.black54),
            ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) => Dialog(
    backgroundColor: Colors.white,
    insetPadding: const EdgeInsets.all(12),
    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(22)),
    child: ConstrainedBox(
      constraints: const BoxConstraints(maxWidth: 468),
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(18, 10, 18, 20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    park ? '한강공원 주차 가능 예측 · 예시값' : '지하철 승하차 예측 · ${names[p]}',
                    style: const TextStyle(
                      color: blue,
                      fontSize: 13,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ),
                CloseButton(),
              ],
            ),
            slides(
              line,
              park ? 1 : 3,
              jump,
              Row(
                children: [
                  Icon(
                    Icons.circle,
                    size: 13,
                    color: park
                        ? blue
                        : line == 2
                        ? ink
                        : Color(colors[line == 0 ? p : p + 4]),
                  ),
                  const SizedBox(width: 7),
                  Text(
                    park
                        ? '여의도 한강공원 ${p == 2 ? 1 : 3}주차장'
                        : '${names[p]} ${lines[p][line]}',
                    style: bold.copyWith(fontSize: 21),
                  ),
                ],
              ),
            ),
            Container(
              margin: const EdgeInsets.symmetric(vertical: 13),
              padding: const EdgeInsets.all(11),
              decoration: BoxDecoration(
                color: const Color(0xfffffbeb),
                border: Border.all(color: const Color(0xfffde68a)),
                borderRadius: BorderRadius.circular(10),
              ),
              child: const Row(
                children: [
                  Icon(Icons.warning_amber_rounded, color: Color(0xffb45309)),
                  SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      '대규모 시위, 마라톤 또는 콘서트·축제 등이 있는 날은 예측 성능이 크게 떨어질 수 있습니다.',
                      style: TextStyle(color: Color(0xff92400e), fontSize: 12),
                    ),
                  ),
                ],
              ),
            ),
            slides(
              mode,
              2,
              (n) => setState(() => mode = n),
              Column(
                children: [
                  Row(
                    children: [
                      if (mode == 0)
                        pick(hour, (n) => hour = n)
                      else ...[
                        pick(start, (n) {
                          start = n;
                          end = math.max(n, end);
                        }),
                        const Text(' ~ '),
                        pick(end, (n) {
                          end = n;
                          start = math.min(n, start);
                        }),
                      ],
                      Text(
                        mode == 1
                            ? ' 시간 뒤 예측 추이'
                            : park
                            ? ' 시간 뒤 주차 가능 대수 예측'
                            : ' 시간 뒤 승하차 예측',
                        style: bold,
                      ),
                    ],
                  ),
                  Text(
                    mode == 0 ? '옆으로 밀어 구간 추이 그래프 보기' : '옆으로 밀어 단일 시간 보기',
                    style: const TextStyle(fontSize: 11, color: Colors.black54),
                  ),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 10),
              child: Text(
                park
                    ? '조회 가능 범위  1 ~ $limit시간 뒤'
                    : line == 2 && limit < 48
                    ? '노선별 기준 시각이 달라 공통 $limit시간만 합산합니다.'
                    : '모델 기준 시각에서 1 ~ $limit시간 뒤',
                style: const TextStyle(fontSize: 12, color: Colors.black54),
              ),
            ),
            FutureBuilder<List<Reading>>(
              future: data,
              builder: (_, s) {
                if (s.connectionState != ConnectionState.done)
                  return const LinearProgressIndicator();
                if (s.hasError)
                  return Column(
                    children: [
                      Text(
                        '예측을 가져오지 못했습니다.\n${s.error}',
                        maxLines: 4,
                        overflow: TextOverflow.ellipsis,
                      ),
                      TextButton(
                        onPressed: () => setState(() {
                          cache.clear();
                          data = fetch();
                        }),
                        child: const Text('다시 시도'),
                      ),
                    ],
                  );
                return results(s.data!);
              },
            ),
          ],
        ),
      ),
    ),
  );
}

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
