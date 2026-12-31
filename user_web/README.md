# 사용자 Flutter Web

## 프런트엔드 설계

지도 위에 주차 가능 면수와 승하차 인원을 함께 표현하기 위해 Flutter의 화면 상태 관리와 Google Maps JavaScript API를 연결했다. 교통량을 도로 구간과 차량 애니메이션으로 시각화하고, 예측 시간 선택과 상세 그래프를 분리해 공간 정보와 시간 정보를 함께 탐색할 수 있도록 구성했다. 주야간 테마와 현재 기상 효과를 별도 모듈로 관리하며, 모바일 화면 크기와 터치 조작을 고려한 UI를 적용했다.

## 구성 및 참고

지도, 전체 보기, 주차 가능 면수와 지하철 승하차 예측을 제공한다. 지도·교통량·기상 표시와 예측 API 연동을 담당한다.

[lib](lib/README.md) · [assets](assets/README.md) · [fonts](fonts/README.md) · [test](test/README.md) · [web](web/README.md)

Flutter SDK를 준비하고 이 디렉토리에서 `flutter pub get`, `flutter test`를 실행한다. 배포는 루트에서 `python build_web.py --user-only`를 사용한다. API 키는 서버 런타임 설정을 사용하며 브라우저 키에 API 및 HTTP referrer 제한을 설정한다. [통합 안내](../WEB_INTEGRATION.md).
