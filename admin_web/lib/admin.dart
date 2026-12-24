import 'guide.dart';

import 'dart:convert';
import 'dart:js_interop';

import 'package:web/web.dart' as web;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'data.dart';
import 'calendar.dart';
import 'chart.dart';

class Admin extends StatelessWidget {
  const Admin({super.key});
  @override
  Widget build(BuildContext context) => DefaultTabController(
    length: 2,
    child: Scaffold(
      appBar: AppBar(
        title: const Text('서울 이동 예측 · 관리자'),
        bottom: const TabBar(
          tabs: [
            Tab(text: '연도별 공휴일·명절'),
            Tab(text: '주차장 평가'),
          ],
        ),
      ),
      body: const Center(child: ConstrainedAdmin()),
    ),
  );
}

class ConstrainedAdmin extends StatelessWidget {
  const ConstrainedAdmin({super.key});
  @override
  Widget build(BuildContext context) => ConstrainedBox(
    constraints: const BoxConstraints(maxWidth: 850),
    child: const TabBarView(
      physics: NeverScrollableScrollPhysics(),
      children: [Editor(), History()],
    ),
  );
}

class Editor extends StatefulWidget {
  const Editor({super.key});
  @override
  State<Editor> createState() => _EditorState();
}

class _EditorState extends State<Editor> with AutomaticKeepAliveClientMixin {
  @override
  bool get wantKeepAlive => true;
  final year = TextEditingController(
        text: DateTime.now()
            .toUtc()
            .add(const Duration(hours: 9))
            .year
            .toString(),
      ),
      source = TextEditingController();
  bool busy = false, ok = false;
  String message = '';
  @override
  void dispose() {
    year.dispose();
    source.dispose();
    super.dispose();
  }

  void report(String s, [bool good = false]) {
    if (mounted)
      setState(() {
        message = s;
        ok = good;
      });
  }

  void file() {
    final input = web.HTMLInputElement()
      ..type = 'file'
      ..accept = '.json,application/json';
    input.onChange.first.then((_) async {
      try {
        final f = input.files?.item(0);
        if (f == null || !mounted) return;
        if (f.size > 1000000) throw const FormatException('1MB 이하 파일을 선택하세요.');
        final raw = (await f.text().toDart).toDart;
        if (!mounted) return;
        source.text = raw;
        check(false);
      } catch (e) {
        report('$e');
      }
    });
    input.click();
  }

  Future<void> loadSaved() async {
    final y = int.tryParse(year.text) ?? 0;
    if (y < 1900 || y > 2200) return report('1900~2200 사이의 연도를 입력하세요.');
    if (source.text.trim().isNotEmpty) {
      final replace = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('입력 내용을 덮어쓸까요?'),
          content: Text('서버에서 $y년 달력을 불러오면 편집 중인 내용이 바뀝니다.'),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('취소'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: const Text('불러오기'),
            ),
          ],
        ),
      );
      if (!mounted || replace != true) return;
    }
    setState(() => busy = true);
    try {
      final result = await request('/api/admin/calendars/$y');
      if (!mounted) return;
      final raw = const JsonEncoder.withIndent(
        '  ',
      ).convert(result['document']);
      validate(raw, y);
      source.text = raw;
      report('$y년 저장본을 불러왔습니다.', true);
    } catch (e) {
      report('$e');
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> check(bool save) async {
    try {
      final y = int.tryParse(year.text) ?? 0;
      final doc = validate(source.text, y, draft: true);
      report('$y년 · 공휴일 ${doc["holidays"].length}일 · 명절 2건 검증 완료', true);
      if (!save) return;
      final confirm = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text('$y년 달력 저장'),
          content: const Text(
            '공휴일과 명절 날짜를 검토하셨습니까? 승인하면 서버에 보내는 사본의 reviewed가 true로 변경되고 같은 연도의 기존 달력이 교체됩니다.',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('취소'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: const Text('검토 완료 후 저장'),
            ),
          ],
        ),
      );
      if (confirm != true || !mounted) return;
      setState(() => busy = true);
      final r = await request(
        '/api/admin/calendars/$y',
        body: {...doc, 'reviewed': true},
      );
      if (r['saved'] != true || r['year'] != y) throw Exception('저장 확인 실패');
      report('$y년 달력을 저장했습니다.', true);
    } catch (e) {
      report('$e');
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    return ListView(
      padding: const EdgeInsets.all(18),
      children: [
        const Text(
          '연도별 달력 등록',
          style: TextStyle(fontSize: 22, fontWeight: FontWeight.bold),
        ),
        const SizedBox(height: 8),
        const Text(
          '안내문과 대상 연도의 JSON 양식을 함께 복사해 조사에 사용하세요. 결과는 reviewed가 false인 상태로 붙여넣고, 날짜를 검토한 뒤 저장을 승인하세요.',
        ),
        const SizedBox(height: 16),
        Wrap(
          spacing: 12,
          runSpacing: 10,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            SizedBox(
              width: 115,
              child: TextField(
                enabled: !busy,
                controller: year,
                onChanged: (_) => setState(() => message = ''),
                inputFormatters: [
                  FilteringTextInputFormatter.digitsOnly,
                  LengthLimitingTextInputFormatter(4),
                ],
                decoration: const InputDecoration(
                  labelText: '대상 연도',
                  border: OutlineInputBorder(),
                ),
              ),
            ),
            OutlinedButton(
              onPressed: busy ? null : loadSaved,
              child: const Text('서버에서 불러오기'),
            ),
            OutlinedButton.icon(
              onPressed: busy ? null : file,
              icon: const Icon(Icons.upload_file),
              label: const Text('JSON 불러오기'),
            ),
            OutlinedButton(
              onPressed: busy
                  ? null
                  : () {
                      source.text = template(
                        int.tryParse(year.text) ??
                            DateTime.now()
                                .toUtc()
                                .add(const Duration(hours: 9))
                                .year,
                      );
                      report('');
                    },
              child: const Text('양식 넣기'),
            ),
          ],
        ),
        const SizedBox(height: 16),
        const CodeBlock('조사 안내문 · text', instructions),
        if (RegExp(r'^[1-9][0-9]{3}$').hasMatch(year.text))
          CodeBlock(
            'calendar_template.json · JSON',
            template(int.parse(year.text)),
          )
        else
          const Text('양식을 보려면 네 자리 연도를 입력하세요.'),
        const Text('조사 결과 입력', style: bold),
        const Text(
          'holidays의 각 항목에 date와 name을 입력하세요. 형식 검증은 실제 공휴일의 누락 여부까지 확인하지 않습니다.',
        ),
        const SizedBox(height: 10),
        TextField(
          enabled: !busy,
          controller: source,
          minLines: 9,
          maxLines: 16,
          onChanged: (_) => report(''),
          style: const TextStyle(fontFamily: 'SeoulSans', fontSize: 14),
          decoration: const InputDecoration(
            filled: true,
            fillColor: Colors.white,
            border: OutlineInputBorder(),
            hintText: 'JSON을 붙여넣거나 파일을 불러오세요.',
          ),
        ),
        const SizedBox(height: 12),
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 12),
          child: Text(
            message,
            style: TextStyle(color: ok ? green : Colors.red),
          ),
        ),
        Wrap(
          spacing: 10,
          children: [
            OutlinedButton(
              onPressed: busy ? null : () => check(false),
              child: const Text('형식 검증'),
            ),
            FilledButton(
              onPressed: busy ? null : () => check(true),
              child: Text(busy ? '저장 중' : '서버에 저장'),
            ),
          ],
        ),
      ],
    );
  }
}

class History extends StatefulWidget {
  const History({super.key});
  @override
  State<History> createState() => _HistoryState();
}

class _HistoryState extends State<History> {
  final snapshot = rootBundle
      .loadString('assets/parking.json')
      .then((s) => jsonDecode(s) as Json);
  String key = 'park1', group = '전체';
  int hour = 1, detail = 0;
  Widget menu<T>(
    List<T> options,
    T value,
    String Function(T) name,
    ValueChanged<T> change,
  ) => DropdownButton<T>(
    value: value,
    items: [
      for (final o in options) DropdownMenuItem(value: o, child: Text(name(o))),
    ],
    onChanged: (v) => setState(() => change(v as T)),
  );
  @override
  Widget build(BuildContext context) => FutureBuilder<Json>(
    future: snapshot,
    builder: (_, s) {
      if (!s.hasData) return const Center(child: CircularProgressIndicator());
      final entry = s.data!['history'][key];
      final rows = [
        for (final r in entry['rows'])
          if (r[0] == hour) Reading(DateTime.parse(r[1]), r[2], r[3]),
      ]..sort((a, b) => a.date.compareTo(b.date));
      final scores = s.data!['scores'][key] as List;
      return ListView(
        padding: const EdgeInsets.all(20),
        children: [
          Wrap(
            spacing: 24,
            children: [
              menu(
                ['park1', 'park3'],
                key,
                (k) => names[k == 'park1' ? 2 : 3],
                (v) {
                  key = v;
                  group = '전체';
                  detail = 0;
                },
              ),
              menu([1, 3], hour, (i) => '$i시간 뒤', (i) => hour = i),
            ],
          ),
          const Text('건별 예측값과 실측값', style: bold),
          Text('${entry["group"]} · 기존 평가 자료 · 상한 적용 전'),
          Chart(rows, '실측', '예측'),
          ExpansionTile(
            title: Text('건별 수치 ${rows.length}건'),
            children: [
              for (final r in rows)
                Text(
                  '${stamp(r.date)}   실측 ${fmt(r.a)}대   예측 ${r.b.toStringAsFixed(1)}대',
                ),
            ],
          ),
          const SizedBox(height: 20),
          const Text('평균 절대 오차 (MAE)', style: bold),
          Wrap(
            spacing: 18,
            children: [
              menu(
                <String>{'전체', for (final r in scores) r['group']}.toList(),
                group,
                (v) => v,
                (v) => group = v,
              ),
              menu(
                [0, 1, 2, 3, 4, 5, 6],
                detail,
                (i) => i == 0 ? '전체 시점' : '$i시간 뒤',
                (v) => detail = v,
              ),
            ],
          ),
          for (final r in scores)
            if ((group == '전체' || r['group'] == group) &&
                (detail == 0 || r['detail'] == detail))
              ListTile(
                title: Text(r['model']),
                subtitle: Text(
                  '${r["group"]} · +${r["detail"]}시간 · ${r["count"]}건',
                ),
                trailing: Text(
                  '${r["value"].toStringAsFixed(2)}대',
                  style: bold,
                ),
              ),
        ],
      );
    },
  );
}
