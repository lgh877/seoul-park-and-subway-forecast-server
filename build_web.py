"""Rebuild both UI bundles from the two Flutter projects."""
import shutil
import sys
import subprocess
from pathlib import Path

from web_bundle_check import check_bundle
from web_cache import prepare_user_bundle

ROOT = Path(__file__).resolve().parent


def build(name):
    project = ROOT / (name + "_web")
    flutter = shutil.which("flutter")
    if not flutter:
        raise SystemExit("Flutter SDK가 PATH에 없습니다.")
    args = [flutter, "build", "web", "--release", "--no-pub", "--base-href", f"/{name}/"]
    subprocess.run([flutter, "pub", "get"] + (["--offline"] if "--offline" in sys.argv else []), cwd=project, check=True)
    subprocess.run(args, cwd=project, check=True)
    return project / "build" / "web"


if __name__ == "__main__":
    names = ("user",) if "--user-only" in sys.argv else ("user", "admin")
    if "--check" in sys.argv:
        for name in names:
            check_bundle(ROOT / "web_dist" / name)
        print("배포 파일 검사 통과")
        sys.exit(0)
    bundles = {name: build(name) for name in names}
    if "user" in bundles:
        prepare_user_bundle(bundles["user"])
    for src in bundles.values():
        check_bundle(src)
    for name, src in bundles.items():
        dst = ROOT / "web_dist" / name
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".last_build_id", "*.symbols", "skwasm*", "wimp.*", "webparagraph"))
    print("웹 빌드 완료. FastAPI 서버를 재시작하세요.")
