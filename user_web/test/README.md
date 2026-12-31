# 사용자 웹 테스트

## UI 회귀 검증

API 계약 테스트와 위젯 테스트를 분리해 데이터 파싱, 시간 선택 제스처, 화면 크기별 배치, 기상 효과 및 주차 요청 상태의 회귀를 검증하도록 구성했다. 실제 지도 API와 브라우저 렌더링은 별도 검증이 필요하다.

## 구성 및 참고

API 계약·파싱(`contract_test.dart`, `data_test.dart`), 예측 제스처(`forecast_gestures_test.dart`), 지도 UI(`map_design_test.dart`), 주야간·전체 보기(`night_overview_test.dart`), 주차 lazy 회귀(`parking_lazy_regression_test.dart`)를 검사한다. 상위 프로젝트에서 `flutter test`를 실행한다. 실제 Google Maps 렌더링은 브라우저에서 별도로 확인한다.
