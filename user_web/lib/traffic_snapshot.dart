import 'data.dart';

/// Independent UI-only snapshot. Never invokes prediction endpoints.
class TrafficSnapshot {
  final values = <String, num?>{};
  final status = {'yeouido': '조회 중', 'gangnam': '조회 중'};
  final timestamps = <String, String>{};
  final quality = <String, String>{};
  void failed(String group, String reason) {
    final date = timestamps[group];
    status[group] = date == null ? reason : '$date · 이전 자료 ($reason)';
  }

  void apply(Json response, List<Road> roads) {
    final regions = response['regions'];
    if (regions is! Map) throw const FormatException('regions 누락');
    for (final group in status.keys.toList()) {
      try {
        final region = regions[group];
        if (region is! Map) throw const FormatException('지역 누락');
        final state = region['status'];
        final raw = region['timestamp'];
        final sample = region['latest_traffic_sample'];
        final q = region['data_quality'];
        if (raw is String &&
            sample is Map &&
            (state == 'ready' || state == 'error')) {
          final date = stamp(kst(raw));
          for (final road in roads.where((r) => r.group == group)) {
            for (final direction in road.dirs) {
              final key = '${road.id}_$direction';
              final v = sample[key];
              final valid =
                  v is num &&
                  v.isFinite &&
                  v >= 0 &&
                  !(q is Map && q[key] == 'missing');
              values[key] = valid ? v : null;
              quality[key] = valid ? 'unknown' : 'missing';
            }
          }
          timestamps[group] = date;
          status[group] = region['stale'] == true || state == 'error'
              ? '$date · 이전 자료'
              : date;
        } else if (state == 'empty') {
          timestamps.remove(group);
          for (final road in roads.where((r) => r.group == group)) {
            for (final d in road.dirs) {
              values['${road.id}_$d'] = null;
              quality['${road.id}_$d'] = 'missing';
            }
          }
          status[group] = '자료 없음';
        } else {
          failed(group, state == 'loading' ? '준비 중' : '조회 오류');
        }
      } catch (_) {
        failed(group, '응답 오류');
      }
    }
  }
}
