"""Local model loader and Python 3.14 compatibility bridge."""
import hashlib
import io
import os
import json
import subprocess
from functools import lru_cache
from pathlib import Path
import sys

SHA = "b3934155a369722d08adc16792d543453cd889e84d77ce6a885117f4117b5fb1"


@lru_cache(maxsize=1)
def load():
    if sys.version_info[:2] != (3, 14):
        raise RuntimeError("1주차장 발행에는 Python 3.14가 필요합니다.")
    import joblib
    path = Path(__file__).parent / "models" / "park1_uncapped_v1.joblib"
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA:
        raise ValueError("1주차장 모델 SHA-256 불일치")
    return joblib.load(io.BytesIO(data))


def forecast(**kwargs):
    if sys.version_info[:2] == (3, 14):
        return load()(**kwargs)
    root = Path(__file__).resolve().parent
    default = root / ".venv-park1" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    executable = os.getenv("PARK1_PYTHON", str(default))
    result = subprocess.run([executable, str(Path(__file__).resolve())],
                            input=json.dumps(kwargs), text=True, encoding="utf-8",
                            capture_output=True, timeout=30, check=True, cwd=root)
    return json.loads(result.stdout)


if __name__ == "__main__":
    print(json.dumps(load()(**json.load(sys.stdin)), allow_nan=False))
