import 'dart:math' as math;

import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter/scheduler.dart';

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
  bool get p3 => p == 3;
  int get limit => p3
      ? parking3Hours.length
      : park
      ? 6
      : available;
  String displayTime(DateTime t) =>
      park && t.minute != 0 ? '${stamp(t)} ${t.minute}분' : stamp(t);
  late int line = widget.line, end = math.min(12, limit);
  int mode = 0, start = 1;
  int hour = 3;
  final cache = <String, Future<List<Reading>>>{};
  late Future<List<Reading>> data = fetch();
  Future<List<Reading>> fetch() async {
    if (park) return parkingForecast(p3 ? 3 : 1);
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

    double dx = 0;
    return GestureDetector(
      dragStartBehavior: DragStartBehavior.down,
      onHorizontalDragStart: (_) => dx = 0,
      onHorizontalDragUpdate: (e) => dx += e.delta.dx,
      onHorizontalDragEnd: (e) {
        final speed = e.primaryVelocity ?? 0;
        if (dx.abs() >= 32 || speed.abs() >= 250) {
          go(i + ((dx.abs() >= 32 ? dx : speed) < 0 ? 1 : -1));
        }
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
                  child: _Slide(
                    i,
                    FittedBox(fit: BoxFit.scaleDown, child: child),
                  ),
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
                      child: AnimatedContainer(
                        duration: const Duration(milliseconds: 190),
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

  Widget pick(int v, ValueChanged<int> change) => _Hour(
    v,
    limit,
    (n) => setState(() => change(n)),
    p3 ? parking3Hours : null,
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
  late Future<ParkingObservation> observation = currentParking(p3 ? 3 : 1);

  Widget currentCard() => FutureBuilder<ParkingObservation>(
    future: observation,
    builder: (_, snapshot) {
      final item = snapshot.data;
      if (snapshot.connectionState != ConnectionState.done) {
        return const LinearProgressIndicator();
      }
      return Card(
        child: ListTile(
          title: Text(item == null
              ? '관측값을 가져오지 못했습니다'
              : '${item.stale ? "마지막 관측" : "주차 가능"}  ${fmt(item.spaces)}대',
              style: bold),
          subtitle: Text(item == null
              ? '${snapshot.error}'
              : '${displayTime(item.time)} 기준 · 한국시간${item.stale ? " · 수집 지연" : ""}'),
          trailing: IconButton(
            tooltip: '새로고침',
            icon: const Icon(Icons.refresh),
            onPressed: () => setState(() {
              observation = currentParking(p3 ? 3 : 1);
              data = fetch();
            }),
          ),
        ),
      );
    },
  );

  Widget results(List<Reading> rows) {
    final row = rows[hour - 1];
    final slice = rows.sublist(start - 1, end);
    const cap = 785;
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
                ? '${displayTime(row.date)}  ·  한국시간'
                : '${displayTime(slice.first.date)} ~ ${displayTime(slice.last.date)}',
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
              p == 2
                  ? '포털 관측 기준 · 구획수 상한 미적용'
                  : park
                  ? '총 $cap면  ·  ${row.a / cap >= .25
                        ? "여유"
                        : row.a / cap >= .1
                        ? "혼잡"
                        : "만차 임박"}'
                  : '승하차 합계  ${fmt(row.a + row.b)}명',
            ),
          ] else ...[
            Chart(slice, park ? '주차 가능' : '승차', park ? null : '하차'),
            Material(
              color: Colors.transparent,
              child: ExpansionTile(
                title: const Text('시간별 수치'),
                children: [
                  for (final r in slice)
                    Text(
                      '${displayTime(r.date)}   ${fmt(r.a)}${park ? "대" : "명  /  ${fmt(r.b)}명"}',
                    ),
                ],
              ),
            ),
          ],
          if (park)
            Text(
              '관측 기준  ${displayTime(rows.first.date.subtract(const Duration(hours: 1)))} · 한국시간',
              style: const TextStyle(fontSize: 12, color: Colors.black54),
            ),
          if (!park)
            Text(
              line == 2 && limit < 48
                  ? '공통 예측 시작  ${displayTime(rows.first.date)}'
                  : '모델 기준  ${displayTime(rows.first.date.subtract(const Duration(hours: 1)))}',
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
                    p3
                        ? '한강공원 주차 가능 예측 · 3주차장'
                        : park
                        ? '한강공원 주차 가능 예측 · 1주차장'
                        : '지하철 승하차 예측 · ${names[p]}',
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
            if (park) currentCard(),
            if (p == 2)
              const Text('정각 근처의 관측으로 예측합니다. 다음 날짜의 값은 기준 관측값을 유지합니다.',
                  style: TextStyle(fontSize: 12, color: Colors.black54)),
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
                    mode == 0
                        ? '↕ 시간 조절  ·  ← 구간 추이 보기'
                        : '↕ 시간 조절  ·  → 단일 시간 보기',
                    style: const TextStyle(fontSize: 11, color: Colors.black54),
                  ),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 10),
              child: Text(
                p3
                    ? '관측 기준 1~6시간 뒤 · 1시간 간격'
                    : park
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
                return AnimatedSize(
                  duration: const Duration(milliseconds: 210),
                  curve: Curves.easeOut,
                  alignment: Alignment.topCenter,
                  child: results(s.data!),
                );
              },
            ),
          ],
        ),
      ),
    ),
  );
}

class _Slide extends StatefulWidget {
  final int index;
  final Widget child;
  final bool vertical;
  const _Slide(this.index, this.child, {this.vertical = false});
  @override
  State<_Slide> createState() => _SlideState();
}

class _SlideState extends State<_Slide> {
  double direction = 1;
  @override
  void didUpdateWidget(_Slide old) {
    super.didUpdateWidget(old);
    if (old.index != widget.index) {
      direction = widget.index > old.index ? 1 : -1;
    }
  }

  @override
  Widget build(BuildContext context) => ClipRect(
    child: AnimatedSwitcher(
      duration: const Duration(milliseconds: 190),
      switchInCurve: Curves.easeOut,
      switchOutCurve: Curves.easeIn,
      transitionBuilder: (child, animation) => AnimatedBuilder(
        animation: animation,
        child: child,
        builder: (_, content) {
          final outgoing = animation.status == AnimationStatus.reverse;
          final d = (1 - animation.value) * direction * (outgoing ? -1 : 1);
          return IgnorePointer(
            ignoring: outgoing,
            child: FractionalTranslation(
              translation: widget.vertical ? Offset(0, d) : Offset(.28 * d, 0),
              child: Opacity(opacity: animation.value, child: content),
            ),
          );
        },
      ),
      child: KeyedSubtree(key: ValueKey(widget.index), child: widget.child),
    ),
  );
}

class _Hour extends StatefulWidget {
  final int value, limit;
  final ValueChanged<int> change;
  final List<int>? hours;
  int label(int index) => hours?[index - 1] ?? index;
  const _Hour(this.value, this.limit, this.change, this.hours);

  @override
  State<_Hour> createState() => _HourState();
}

class _HourState extends State<_Hour> {
  double distance = 0;
  late int current;

  void drag(DragUpdateDetails details) {
    distance -= details.delta.dy;
    final steps = (distance / 22).truncate();
    if (steps == 0) return;
    distance -= steps * 22;
    final next = (current + steps).clamp(1, widget.limit).toInt();
    if (next != current) widget.change(current = next);
  }

  @override
  Widget build(BuildContext context) => GestureDetector(
    behavior: HitTestBehavior.opaque,
    dragStartBehavior: DragStartBehavior.down,
    onVerticalDragStart: (_) {
      current = widget.value;
      distance = 0;
    },
    onVerticalDragUpdate: drag,
    child: Container(
      padding: const EdgeInsets.symmetric(horizontal: 8),
      decoration: BoxDecoration(
        color: const Color(0xffeff6ff),
        borderRadius: BorderRadius.circular(9),
      ),
      child: Stack(
        alignment: Alignment.centerLeft,
        children: [
          IgnorePointer(
            child: ExcludeSemantics(
              child: SizedBox(
                width: 25,
                child: _Slide(
                  widget.value,
                  Text(
                    '${widget.label(widget.value)}',
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      fontSize: 17,
                      color: blue,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  vertical: true,
                ),
              ),
            ),
          ),
          DropdownButton<int>(
            value: widget.value,
            underline: const SizedBox(),
            style: const TextStyle(
              fontSize: 17,
              fontFamily: 'SeoulSans',
              color: blue,
              fontWeight: FontWeight.bold,
            ),
            selectedItemBuilder: (_) => [
              for (int j = 1; j <= widget.limit; j++)
                Semantics(
                  label: '${widget.label(j)}시간 뒤',
                  child: const SizedBox(width: 25),
                ),
            ],
            items: [
              for (int j = 1; j <= widget.limit; j++)
                DropdownMenuItem(value: j, child: Text('${widget.label(j)}')),
            ],
            onChanged: (n) {
              if (n != null) widget.change(n);
            },
          ),
        ],
      ),
    ),
  );
}

class Chart extends StatefulWidget {
  final List<Reading> rows;
  final String first;
  final String? second;
  const Chart(this.rows, this.first, this.second, {super.key});

  @override
  State<Chart> createState() => _ChartState();
}

class _ChartState extends State<Chart> with SingleTickerProviderStateMixin {
  static const double decay = 0.6931471805599453; // ln(2), per second
  static const double absoluteDecay = 0.15; // hours/s²
  late final Ticker inertia = createTicker(tickInertia);
  Duration previousTick = Duration.zero;
  double velocity = 0;
  bool touch = false;

  void stopInertia() {
    if (inertia.isActive) inertia.stop();
    velocity = 0;
    previousTick = Duration.zero;
  }

  void tickInertia(Duration elapsed) {
    final dt = (elapsed - previousTick).inMicroseconds / 1000000;
    previousTick = elapsed;
    if (dt <= 0) return;
    final speed = velocity.abs();
    final direction = velocity.sign;
    final bias = absoluteDecay / decay;
    final duration = math.min(dt, math.log(1 + speed / bias) / decay);
    final factor = math.exp(-decay * duration);
    final distance = (speed + bias) * (1 - factor) / decay - bias * duration;
    final next = (left + direction * distance).clamp(0.0, extent - span).toDouble();
    setState(() => left = next);
    velocity = direction * math.max(0.0, (speed + bias) * factor - bias);
    if (duration < dt || velocity.abs() < .001 || next == 0 || next == extent - span) {
      stopInertia();
    }
  }

  @override
  void dispose() {
    inertia.dispose();
    super.dispose();
  }

  double get extent => (widget.rows.length - 1).toDouble();
  double get minimum => math.min(6.0, extent);
  double left = 0;
  late double span = extent;
  double anchor = 0, initialSpan = 0;

  @override
  void didUpdateWidget(Chart old) {
    super.didUpdateWidget(old);
    if (old.rows.length != widget.rows.length ||
        old.rows.first.date != widget.rows.first.date) {
      stopInertia();
      left = 0;
      span = extent;
    }
  }

  void view(double width, double focus, double fraction) {
    stopInertia();
    setState(() {
      span = width.clamp(minimum, extent).toDouble();
      left = (focus - fraction * span).clamp(0.0, extent - span).toDouble();
    });
  }

  void zoom(double factor) => view(span * factor, left + span / 2, .5);

  @override
  Widget build(BuildContext context) {
    final from = widget.rows.first.date;
    String at(double offset) {
      final time = from.add(Duration(minutes: (offset * 60).round()));
      return "${time.day}일 ${time.hour}:${time.minute.toString().padLeft(2, '0')}";
    }

    return Column(
      children: [
        Wrap(
          spacing: 16,
          children: [
            Text('● ${widget.first}', style: const TextStyle(color: blue)),
            if (widget.second != null)
              Text('● ${widget.second}', style: const TextStyle(color: green)),
          ],
        ),
        if (extent > minimum) ...[
          Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              IconButton(
                tooltip: '축소',
                icon: const Icon(Icons.zoom_out),
                onPressed: span < extent ? () => zoom(2) : null,
              ),
              Text(
                '${span.toStringAsFixed(span == span.round() ? 0 : 1)}시간',
                style: bold,
              ),
              IconButton(
                tooltip: '확대',
                icon: const Icon(Icons.zoom_in),
                onPressed: span > minimum ? () => zoom(.5) : null,
              ),
              TextButton(
                onPressed: span < extent ? () => view(extent, 0, 0) : null,
                child: const Text('전체'),
              ),
            ],
          ),
          Text(
            '${at(left)} ~ ${at(left + span)}',
            style: const TextStyle(fontSize: 12, color: blue),
          ),
        ],
        SizedBox(
          height: 186,
          width: double.infinity,
          child: LayoutBuilder(
            builder: (_, size) {
              double fraction(Offset p) =>
                  (p.dx - 44) / math.max(1.0, size.maxWidth - 62);
              final plot = CustomPaint(
                painter: Plot(widget.rows, widget.second != null, left, span),
              );
              if (extent <= minimum) return plot;
              return Listener(
                onPointerDown: (event) {
                  stopInertia();
                  touch = event.kind == PointerDeviceKind.touch;
                },
                child: GestureDetector(
                behavior: HitTestBehavior.opaque,
                onScaleStart: (d) {
                  initialSpan = span;
                  anchor = left + span * fraction(d.localFocalPoint);
                },
                onScaleUpdate: (d) {
                  if (d.scale > 0)
                    view(
                      initialSpan / d.scale,
                      anchor,
                      fraction(d.localFocalPoint),
                    );
                },
                onScaleEnd: (d) {
                  if (!touch || span >= extent) return;
                  final speed = -d.velocity.pixelsPerSecond.dx * span /
                      math.max(1.0, size.maxWidth - 62);
                  if (!speed.isFinite || speed.abs() < .05) return;
                  if ((left <= 0 && speed < 0) ||
                      (left >= extent - span && speed > 0)) return;
                  stopInertia();
                  velocity = speed;
                  inertia.start();
                },
                child: plot,
                ),
              );
            },
          ),
        ),
        if (extent > minimum)
          const Text(
            '두 손가락 또는 돋보기로 확대 · 좌우로 끌어 이동',
            style: TextStyle(fontSize: 11, color: Colors.black54),
          ),
      ],
    );
  }
}

class Plot extends CustomPainter {
  final List<Reading> rows;
  final bool both;
  final double left, span;
  Plot(this.rows, this.both, this.left, this.span);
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
    double xAt(int i) => 44 + w * (span == 0 ? .5 : (i - left) / span);

    final ticks = math.max(1, (w / 62).floor());
    final stride = math.max(1, (span / ticks).ceil());
    for (
      int i = left.ceil();
      i <= (left + span).floor() && i < rows.length;
      i++
    ) {
      if (i % stride != 0) continue;
      final date = rows[i].date;
      label(
        !both && date.minute != 0
            ? '${date.hour}:${date.minute}'
            : '${date.day}일 ${date.hour}시',
        xAt(i) - 18,
        h + 17,
      );
    }
    c.save();
    c.clipRect(Rect.fromLTRB(41, 0, 47 + w, h + 15));
    for (int j = 0; j < (both ? 2 : 1); j++) {
      final p = Paint()
        ..color = j == 0 ? blue : green
        ..strokeWidth = 2;
      Offset? last;
      for (int i = 0; i < rows.length; i++) {
        final r = rows[i];
        final x = xAt(i);
        final o = Offset(x, 10 + h * (1 - (j == 0 ? r.a : r.b) / max));
        if (last != null) c.drawLine(last, o, p);
        if (span < 24) c.drawCircle(o, 3, p);
        last = o;
      }
    }
    c.restore();
  }

  @override
  bool shouldRepaint(Plot old) => true;
}
