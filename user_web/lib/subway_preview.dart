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
    final text = switch (index) {
      0 => line(routes[0], hour),
      1 => '5호선\n${line(routes[1], hour)}\n9호선\n${line(routes[2], hour)}',
      4 => line(routes[3], hour),
      5 => '2호선\n${line(routes[0], hour)}\n신분당선\n${line(routes[3], hour)}',
      _ => '',
    };
    final target = origin?.add(Duration(hours: hour));
    return target == null ? text : '${stamp(target)}\n$text';
  }
}
