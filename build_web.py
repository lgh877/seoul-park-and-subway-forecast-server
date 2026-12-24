"""Rebuild both UI bundles from the two Flutter projects."""
import os
import shutil
import sys
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def build(name):
    project = ROOT / (name + "_web")
    flutter = shutil.which("flutter")
    if not flutter:
        raise SystemExit("Flutter SDK가 PATH에 없습니다.")
    args = [flutter, "build", "web", "--release", "--no-pub", "--base-href", f"/{name}/"]
    if name == "user" and os.environ.get("GOOGLE_MAPS_API_KEY"):
        args.append("--dart-define=GOOGLE_MAPS_API_KEY=" + os.environ["GOOGLE_MAPS_API_KEY"])
    subprocess.run([flutter, "pub", "get"] + (["--offline"] if "--offline" in sys.argv else []), cwd=project, check=True)
    subprocess.run(args, cwd=project, check=True)
    return project / "build" / "web"


if __name__ == "__main__":
    bundles = {name: build(name) for name in ("user", "admin")}
    for name, src in bundles.items():
        dst = ROOT / "web_dist" / name
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".last_build_id", "*.symbols", "skwasm*", "wimp.*", "webparagraph"))
    print("웹 빌드 완료. FastAPI 서버를 재시작하세요.")
