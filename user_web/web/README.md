# 사용자 웹 진입 파일

## 지도 연동 방식

Flutter 웹과 Google Maps의 DOM 기반 렌더링을 연결하기 위해 JavaScript 브리지를 구성했다. 지도 객체를 재사용하고 도로·차량·마커·말풍선 오버레이를 갱신하는 방식으로 지도 초기화를 반복하는 비용을 줄이고자 했다. 지도 API 키는 런타임 설정을 사용하며 브라우저에 전달되는 키에는 사용 제한이 필요하다.

## 구성 및 참고

`index.html`, `flutter_bootstrap.js`는 웹 초기화, `google_map.js`는 지도 생성·마커·오버레이 및 Flutter 연동, `manifest.json`, `favicon.png`, [icons](icons/README.md)는 웹 앱 메타데이터 및 아이콘이다. 배포 결과물 대신 이곳의 원본을 수정한다.
