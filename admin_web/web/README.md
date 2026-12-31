# 관리자 웹 진입 파일

## 독립 배포 구조

관리자 웹의 진입점과 앱 메타데이터를 사용자 웹과 분리해 독립적인 빌드 및 URL 경로를 구성했다. 접근 제어는 정적 파일 자체가 아니라 서버에서 담당한다.

## 구성 및 참고

`index.html`, `flutter_bootstrap.js`는 웹 초기화, `manifest.json`, `favicon.png`, [icons](icons/README.md)는 웹 앱 메타데이터 및 아이콘이다. 배포 결과물 대신 이곳의 원본을 수정한다.
