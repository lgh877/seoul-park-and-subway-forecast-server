import 'dart:convert';

import 'package:http/http.dart' as http;

const overrideBase = String.fromEnvironment('API_BASE_URL');
String get base => overrideBase.isNotEmpty
    ? overrideBase
    : Uri.base.path.startsWith('/user/') || Uri.base.path.startsWith('/admin/')
    ? Uri.base.origin
    : 'http://127.0.0.1:8000';
const names = ['강남역', '여의도역', '여의도 1주차장', '여의도 3주차장'];
typedef Json = Map<String, dynamic>;
Future<Json> request(String path, {Json? body}) async {
  final uri = Uri.parse(base.replaceFirst(RegExp(r'/+$'), '') + path);
  final http.Response response;
  try {
    response =
        await (body == null
                ? http.get(uri)
                : http.put(
                    uri,
                    headers: {'Content-Type': 'application/json'},
                    body: utf8.encode(jsonEncode(body)),
                  ))
            .timeout(const Duration(seconds: 90));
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
}
