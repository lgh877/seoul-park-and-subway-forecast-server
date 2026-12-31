# 관리자 Flutter Web

## 운영 화면 분리

공개 사용자 화면과 달력 관리 기능의 책임을 분리하기 위해 별도의 Flutter 프로젝트를 구성했다. 관리 데이터 등록과 검증은 관리자 UI에서 수행하고 접근 제한은 FastAPI에서 처리하여 화면을 숨기는 것만으로 보안을 구현하지 않도록 했다.

## 구성 및 참고

관리자 화면과 연간 달력 등록·검증 UI를 담당한다. 외부 공개용 사용자 화면과 분리한다.

[lib](lib/README.md) · [assets](assets/README.md) · [fonts](fonts/README.md) · [test](test/README.md) · [web](web/README.md)

이 디렉토리에서 `flutter pub get`, `flutter test`를 실행한다. 배포는 루트에서 `python build_web.py`를 사용한다. 관리자 접근 제어는 백엔드에서 유지한다. [통합 안내](../WEB_INTEGRATION.md).
