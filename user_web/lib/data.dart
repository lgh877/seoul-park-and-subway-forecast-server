import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:latlong2/latlong.dart';

const overrideBase = String.fromEnvironment('API_BASE_URL');
String get base => overrideBase.isNotEmpty
    ? overrideBase
    : Uri.base.path.startsWith('/user/') || Uri.base.path.startsWith('/admin/')
    ? Uri.base.origin
    : 'http://127.0.0.1:8000';
const names = ['강남역', '여의도역', '여의도 1주차장', '여의도 3주차장'];
const subs = ['2호선 · 신분당선', '5호선 · 9호선', '63빌딩 앞', '서강대교 남단'];
const lines = [
  ['2호선', '신분당선', '전체'],
  ['5호선', '9호선', '전체'],
];
const ids = [
  ['gangnam_line2', 'gangnam_shinbundang'],
  ['yeouido_line5', 'yeouido_line9'],
];
const points = [
  LatLng(37.49795, 127.0276),
  LatLng(37.5216, 126.9242),
  LatLng(37.522752, 126.9395997),
  LatLng(37.532383, 126.9236764),
  LatLng(37.4963, 127.02845),
];
const colors = [
  0xff00a84d,
  0xff996cac,
  0xff2563eb,
  0xff2563eb,
  0xffd4003b,
  0xffbdb092,
];
typedef Json = Map<String, dynamic>;
Future<Json> request(String path) async {
  final uri = Uri.parse(base.replaceFirst(RegExp(r'/+$'), '') + path);
  final http.Response response;
  try {
    response = await http.get(uri).timeout(const Duration(seconds: 90));
  } on http.ClientException {
    throw Exception('서버 연결 오류 · $uri 주소와 서버 실행 상태를 확인하세요.');
  }
  Json data;
  try {
    data = jsonDecode(utf8.decode(response.bodyBytes)) as Json;
  } catch (_) {
    throw Exception('HTTP ${response.statusCode}: JSON 응답이 아닙니다 ($uri)');
  }
  if (response.statusCode == 202 || data['loading'] == true) {
    throw Exception('로딩 중: ${data['message'] ?? '서버 준비 중'}');
  }
  if (response.statusCode != 200) {
    throw Exception(
      'HTTP ${response.statusCode}: ${data['detail'] ?? data['message'] ?? data['error'] ?? uri}',
    );
  }
  return data;
}

DateTime kst(String s) => DateTime.parse(
  RegExp(r'(Z|[+-]\d\d:\d\d)$').hasMatch(s) ? s : '$s+09:00',
).toUtc().add(const Duration(hours: 9));
String stamp(DateTime t) =>
    '${t.month}/${t.day} ${t.hour.toString().padLeft(2, "0")}시';
String fmt(num n) => n.round().toString().replaceAllMapped(
  RegExp(r'(\d)(?=(\d{3})+$)'),
  (m) => '${m[1]},',
);

class Reading {
  final DateTime date;
  final num a, b;
  Reading(this.date, this.a, [this.b = 0]);
  factory Reading.parse(Json row) => Reading(
    kst(row['target_ts'] ?? row['예측시각']),
    row['boarding_pred'] ?? row['승차인원예측'],
    row['alighting_pred'] ?? row['하차인원예측'],
  );
}

List<Reading> combine(List<Reading> a, List<Reading> b) {
  final second = {for (final r in b) r.date: r};
  final result = <Reading>[];
  for (final r in a) {
    final other = second[r.date];
    if (other != null)
      result.add(Reading(r.date, r.a + other.a, r.b + other.b));
  }
  if (result.isEmpty) throw Exception('두 노선에 공통 예측 시각이 없습니다.');
  return result;
}

List<Reading> parseForecast(Json result, String id) {
  if (result['station'] != id ||
      result['forecasts'] is! List ||
      result['origin_ts'] is! String) {
    throw const FormatException('노선 또는 예측 응답 형식을 확인하세요.');
  }
  final origin = kst(result['origin_ts']);
  final rows = [for (final row in result['forecasts']) Reading.parse(row)];
  if (rows.length != 48) throw const FormatException('예측 시각이 누락되었습니다.');
  for (var i = 0; i < rows.length; i++) {
    final r = rows[i];
    if (r.date != origin.add(Duration(hours: i + 1)) ||
        !r.a.isFinite ||
        !r.b.isFinite ||
        r.a < 0 ||
        r.b < 0) {
      throw const FormatException('예측 시각 또는 승하차 수치 오류');
    }
  }
  return rows;
}

Future<List<Reading>> predict(String id) async =>
    parseForecast(await request('/api/predict/$id?horizon_hours=48'), id);

const parking3Hours = [1, 2, 3, 4, 5, 6];

List<Reading> parseParking3(Json data) => parseParking(data, 3);

List<Reading> parseParking(Json data, int lot) {
  final origin = kst(data['origin_ts']);
  final rows = data['forecasts'];
  if (data['lot'] != lot ||
      (lot != 1 && lot != 3) ||
      (lot == 3 && data['capacity'] != 785) ||
      (lot == 1 && origin != DateTime.utc(origin.year, origin.month, origin.day, origin.hour)) ||
      rows is! List ||
      rows.length != parking3Hours.length) {
    throw FormatException('${lot}주차장 응답 형식 오류');
  }
  return List.generate(rows.length, (i) {
    final row = rows[i];
    final hours = parking3Hours[i];
    final target = kst(row['target_ts']);
    final value = row['available'];
    if (row['hours_ahead'] != hours ||
        value is! int ||
        value < 0 ||
        (lot == 3 && value > 785) ||
        target != origin.add(Duration(hours: hours))) {
      throw FormatException('${lot}주차장 예측 시각 또는 수량 오류');
    }
    return Reading(target, value);
  });
}

Future<List<Reading>> parkingForecast([int lot = 3]) async =>
    parseParking(await request('/api/predict/yeouido_parking$lot'), lot);

class ParkingObservation {
  final DateTime time;
  final int spaces;
  final bool stale;
  ParkingObservation(this.time, this.spaces, this.stale);

  factory ParkingObservation.parse(Json data, int lot) {
    final value = data['observed'];
    if (data['lot'] != lot || value is! int || value < 0 ||
        data['stale'] is! bool || data['origin_ts'] is! String) {
      throw const FormatException('주차 관측값 오류');
    }
    return ParkingObservation(kst(data['origin_ts']), value, data['stale']);
  }
}

Future<ParkingObservation> currentParking(int lot) async =>
    ParkingObservation.parse(
      await request('/api/predict/yeouido_parking$lot/current'), lot,
    );

class Road {
  final Json info;
  final List<LatLng> path;
  Road(Json f)
    : info = f['properties'],
      path = [for (final p in f['geometry']['coordinates']) LatLng(p[1], p[0])];
  String get id => info['id'];
  String get group => info['group'];
  List<String> get dirs => List<String>.from(info['directions']);
  List<LatLng> route(String dir) => dir == '유입' ? path : path.reversed.toList();
  String label(String dir) => dir == '유입'
      ? '${info["start"]} → ${info["end"]}'
      : '${info["end"]} → ${info["start"]}';
}

int density(num? v) => v == null || v <= 0 ? 0 : (v / 400).ceil().clamp(1, 12);
