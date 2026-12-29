import 'package:flutter/material.dart';
import 'data.dart';

/// Displays the selected forecast range, not the chart's zoomed viewport.
class ForecastTable extends StatelessWidget {
  final List<Reading> rows;
  final bool parking;
  const ForecastTable({super.key, required this.rows, required this.parking});

  static const _blue = Color(0xff2563eb);
  static const _green = Color(0xff059669);
  static const _line = Color(0xffe2e8f0);

  String time(DateTime t) =>
      '${t.month}/${t.day} ${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';

  @override
  Widget build(BuildContext context) {
    final widths = <int, TableColumnWidth>{
      0: const FlexColumnWidth(0.85),
      1: const FlexColumnWidth(1.15),
      2: const FlexColumnWidth(1.25),
      if (!parking) 3: const FlexColumnWidth(1.25),
    };
    Widget cell(String text, {bool header = false, bool numeric = false, Color? color}) =>
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 9),
          child: Text(text,
            textAlign: numeric ? TextAlign.right : TextAlign.left,
            style: TextStyle(fontSize: 11, height: 1.25,
              color: color ?? const Color(0xff334155),
              fontWeight: header || numeric ? FontWeight.w600 : FontWeight.normal),
          ),
        );
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const Text('시간별 수치', style: TextStyle(fontWeight: FontWeight.bold)),
        const SizedBox(height: 6),
        Container(
          clipBehavior: Clip.antiAlias,
          decoration: BoxDecoration(border: Border.all(color: _line),
            borderRadius: BorderRadius.circular(10)),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Table(columnWidths: widths, defaultVerticalAlignment: TableCellVerticalAlignment.middle,
              children: [TableRow(decoration: const BoxDecoration(color: Color(0xffe2e8f0)), children: [
                cell('예측 시간', header: true),
                cell('대상 시각', header: true),
                cell(parking ? '주차 가능 면수' : '승차 인원', header: true, numeric: true),
                if (!parking) cell('하차 인원', header: true, numeric: true),
              ])]),
            ConstrainedBox(
              constraints: const BoxConstraints(maxHeight: 260),
              child: SingleChildScrollView(
                primary: false,
                child: Table(columnWidths: widths,
                  defaultVerticalAlignment: TableCellVerticalAlignment.middle,
                  border: const TableBorder(horizontalInside: BorderSide(color: _line)),
                  children: [
                    for (var i = 0; i < rows.length; i++)
                      TableRow(decoration: BoxDecoration(color: i.isEven ? Colors.white : const Color(0xfff8fafc)), children: [
                        cell('${i + 1}시간 뒤'),
                        cell(time(rows[i].date)),
                        cell('약 ${fmt(rows[i].a)}${parking ? '대' : '명'}', numeric: true, color: _blue),
                        if (!parking) cell('약 ${fmt(rows[i].b)}명', numeric: true, color: _green),
                      ]),
                  ],
                ),
              ),
            ),
          ]),
        ),
      ],
    );
  }
}
