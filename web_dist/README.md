# 웹 배포 결과물

## 배포 설계

두 Flutter 프로젝트를 정적 웹 번들로 빌드하고 FastAPI에서 각각의 경로로 제공한다. 소스와 배포 산출물을 분리하고 빌드 스크립트에서 번들 검사를 수행해 수동 복사에 따른 배포 불일치를 줄이고자 했다.

## 구성 및 참고

`user/`는 사용자 웹, `admin/`은 관리자 웹의 Flutter 빌드 결과다. FastAPI가 정적 파일로 제공한다. 각 번들의 assets, canvaskit, icons, JavaScript 및 WASM은 생성물이며 직접 수정하지 않는다.

루트에서 `python build_web.py` 또는 `python build_web.py --user-only`로 재생성하고 `python build_web.py --check`로 검사한다. 빌드 시 하위 번들 디렉토리가 교체된다. 원본은 [user_web](../user_web/README.md), [admin_web](../admin_web/README.md)이다.
