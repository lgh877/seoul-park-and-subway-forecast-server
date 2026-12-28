"""Check public Flutter artifacts without logging matched credentials."""
import re


class UnsafeBundle(ValueError):
    pass


def check_bundle(directory):
    if not (directory / "main.dart.js").is_file():
        raise UnsafeBundle(f"빌드 파일이 없습니다: {directory}")
    for path in directory.rglob("*"):
        if not path.is_file():
            continue
        if path.name.startswith(".env") or re.search(
                rb"AIza[A-Za-z0-9_-]{35}", path.read_bytes()):
            raise UnsafeBundle(f"배포 중단: 키 형식 또는 환경 파일 발견 ({path.relative_to(directory)})")
