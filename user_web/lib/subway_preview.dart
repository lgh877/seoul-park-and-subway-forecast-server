import 'package:flutter/material.dart';
import 'data.dart';

class SubwayPreview {
  static const routes = ['gangnam_line2', 'yeouido_line5', 'yeouido_line9', 'gangnam_shinbundang'];
  final rows = <String, List<Reading>>{};
  final failed = <String>{};
  bool busy = false;
  DateTime? origin;

  Future<void> refresh(VoidCallback changed) async {
    if (busy) return;
    busy = true;
    changed();
    try {
      await Future.wait(routes.map((id) async {
        try {
          rows[id] = await predict(id);
          failed.remove(id);
        } catch (_) {
          failed.add(id);
        }
        // All labels use the same absolute target, even with different origins.
        final origins = rows.values.where((r) => r.isNotEmpty)
            .map((r) => r.first.date.subtract(const Duration(hours: 1)));
        origin = origins.fold<DateTime?>(null, (a, b) => a == null || b.isAfter(a) ? b : a);
        changed();
      }));
    } finally {
      busy = false;
      changed();
    }
  }

  /// Forecast of one route (index into [routes]) for the shared target hour.
  Reading? at(int route, int hour) {
    final target = origin?.add(Duration(hours: hour));
    if (target == null || failed.contains(routes[route])) return null;
    for (final r in rows[routes[route]] ?? <Reading>[]) {
      if (r.date == target) return r;
    }
    return null;
  }

  String missing(int route) => busy && !failed.contains(routes[route]) ? '조회 중' : '예측 없음';

  String line(String id, int hour) {
    final target = origin?.add(Duration(hours: hour));
    if (failed.contains(id)) return '조회 실패';
    for (final r in rows[id] ?? <Reading>[]) {
      if (r.date == target) {
        return '승차 약 ${fmt(r.a)}명\n하차 약 ${fmt(r.b)}명';
      }
    }
    return busy ? '조회 중' : '자료 없음';
  }

  String label(int index, int hour) {
    final indices = switch (index) {
      0 => [0], 1 => [1, 2], 4 => [3], 5 => [0, 3], _ => <int>[],
    };
    final target = origin?.add(Duration(hours: hour));
    return [target == null ? '예측 시각 확인 중' : stamp(target),
      for (final n in indices) '${titles[n]}\n${line(routes[n], hour)}',
    ].join('\n\n');
  }

  static const titles = ['2호선', '5호선', '9호선', '신분당선'];
  static const hues = [Color(0xff008c40), Color(0xff8653ad), Color(0xff8b7546), Color(0xffd4003b)];
}

class SubwayBubble extends StatelessWidget {
  final String label;
  const SubwayBubble({super.key, required this.label});
  @override
  Widget build(BuildContext context) {
    final sections = label.split('\n\n');
    return Material(
      color: Colors.white, elevation: 2, borderRadius: BorderRadius.circular(8),
      clipBehavior: Clip.antiAlias,
      child: Container(
        width: 132,
        decoration: BoxDecoration(border: Border.all(color: const Color(0xff2563eb)), borderRadius: BorderRadius.circular(8)),
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Container(color: const Color(0xffe8eef6), padding: const EdgeInsets.symmetric(vertical: 3, horizontal: 5),
            child: Text(sections.first, textAlign: TextAlign.center, style: const TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: Color(0xff17283e)))),
          for (final section in sections.skip(1)) _section(section),
        ]),
      ),
    );
  }
  Widget _section(String section) {
    final lines = section.split('\n');
    final n = SubwayPreview.titles.indexOf(lines.first);
    final color = n < 0 ? const Color(0xff17283e) : SubwayPreview.hues[n];
    return Container(
      decoration: BoxDecoration(color: Color.alphaBlend(color.withAlpha(14), Colors.white), border: Border(top: const BorderSide(color: Color(0xffcbd5e1)), left: BorderSide(color: color, width: 3))),
      padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 3),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(lines.first, style: TextStyle(fontSize: 10, height: 1.2, fontWeight: FontWeight.bold, color: color)),
        Text(lines.skip(1).join('\n'), style: const TextStyle(fontSize: 10, height: 1.2, color: Color(0xff17283e))),
      ]),
    );
  }
}
