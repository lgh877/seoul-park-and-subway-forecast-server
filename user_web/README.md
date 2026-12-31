# 사용자 Flutter Web

지도, 전체 보기, 주차 가능 면수와 지하철 승하차 예측을 제공한다. 지도·교통량·기상 표시와 예측 API 연동을 담당한다.

[lib](lib/README.md) · [assets](assets/README.md) · [fonts](fonts/README.md) · [test](test/README.md) · [web](web/README.md)

Flutter SDK를 준비하고 이 디렉토리에서 `flutter pub get`, `flutter test`를 실행한다. 배포는 루트에서 `python build_web.py --user-only`를 사용한다. API 키는 서버 런타임 설정을 사용하며 브라우저 키에 API 및 HTTP referrer 제한을 설정한다. [통합 안내](../WEB_INTEGRATION.md).
