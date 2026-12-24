import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

const instructions = '''첨부된 JSON 양식의 year에 해당하는 대한민국 공휴일 및 명절 정보를 조사하여 입력하세요.

이 JSON은 지하철 이용량 예측 모델의 입력 데이터로 사용됩니다. 일반적인 달력 분류와 다른 다음 모델 전용 규칙을 반드시 준수하세요.

- holidays의 각 원소는 {"date": "YYYY-MM-DD", "name": "공휴일 명칭"} 형식의 객체로 입력하세요. 날짜 문자열만 넣으면 저장할 수 없습니다.
- holidays에는 법정공휴일, 대체공휴일, 확정된 임시공휴일, 공휴일로 지정된 선거일 및 근로자의 날을 포함하세요.
- 일반적인 토요일과 일요일은 공휴일로 지정된 경우가 아니라면 추가하지 마세요.
- festivals에는 설날과 추석을 각각 등록하세요.
- main_date에는 음력 명절의 실제 당일을 입력하세요.
- holiday_dates에는 명절 당일, 전날, 다음 날 및 해당 명절에 포함되는 대체공휴일과 관련 임시공휴일을 입력하세요.
- 신정은 holidays에만 등록하고 festivals에는 포함하지 마세요. 서버가 기존 모델의 명절 분류에 자동으로 추가합니다.
- line2_lunar_holiday_dates에는 설날과 추석에 해당하는 음력 명절 휴일을 입력하세요. 신정 및 음력 명절과 무관한 휴일은 제외하세요.
- 날짜는 YYYY-MM-DD 형식을 사용하세요.
- 노동자의 날처럼 회사 운영에 영향을 줄 수 있는 날들도 공휴일로 등록하세요.
- 중복 날짜를 제거하세요.
- 확정되지 않은 임시공휴일은 임의로 추가하지 마세요.
- reviewed는 false로 유지하세요.

공식적인 공휴일 자료를 우선적으로 참고하고, 결과는 기존 구조를 유지한 유효한 JSON으로만 출력하세요.''';

class CodeBlock extends StatelessWidget {
  final String title, code;
  const CodeBlock(this.title, this.code, {super.key});
  @override
  Widget build(BuildContext context) => Container(
    margin: const EdgeInsets.only(bottom: 12),
    padding: const EdgeInsets.all(14),
    decoration: BoxDecoration(
      color: const Color(0xff142139),
      borderRadius: BorderRadius.circular(12),
    ),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                title,
                style: const TextStyle(
                  color: Colors.lightBlueAccent,
                  fontWeight: FontWeight.bold,
                ),
              ),
            ),
            IconButton(
              tooltip: '$title 복사',
              icon: const Icon(Icons.copy, color: Colors.white, size: 19),
              onPressed: () async {
                String msg = '복사했습니다.';
                try {
                  await Clipboard.setData(ClipboardData(text: code));
                } catch (_) {
                  msg = '내용을 선택해 직접 복사하세요.';
                }
                if (context.mounted)
                  ScaffoldMessenger.of(
                    context,
                  ).showSnackBar(SnackBar(content: Text(msg)));
              },
            ),
          ],
        ),
        SelectableText(
          code,
          style: const TextStyle(
            color: Colors.white,
            fontFamily: 'SeoulSans',
            fontSize: 13,
            height: 1.55,
          ),
        ),
      ],
    ),
  );
}
