"""Flutter front ends and the local, token-free calendar editor."""
import json
import logging
import os
import tempfile
from datetime import datetime, timezone
from ipaddress import ip_address
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from web_bundle_check import UnsafeBundle, check_bundle
from calendar_utils import calendar_directory, calendar_source, validate_calendar

logger = logging.getLogger(__name__)
DIST = Path(__file__).resolve().parent / "web_dist"


def _write_file(year, doc):
    directory = calendar_directory()
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=directory, mode="w", encoding="utf-8", delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(doc, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.close()
            os.replace(tmp, directory / f"{year}.json")
        finally:
            tmp.unlink(missing_ok=True)


def _check_editor(request, year):
    # CORS alone cannot prevent writes from non-browser clients.
    try:
        local = request.client and ip_address(request.client.host).is_loopback
    except ValueError:
        local = False
    origin = request.headers.get("origin")
    same_local = (request.url.hostname in {"localhost", "127.0.0.1", "::1"}
                  and origin == f"{request.url.scheme}://{request.url.netloc}")
    if not local or (origin and not same_local and origin not in ADMIN_DEV):
        raise HTTPException(403, "관리자 달력은 서버 PC의 로컬 주소에서만 사용할 수 있습니다.")
    if not 1900 <= year <= 2200:
        raise HTTPException(422, "연도는 1900~2200 범위여야 합니다.")


ADMIN_DEV = {"http://localhost:5174", "http://127.0.0.1:5174"}


def install_web(app: FastAPI, database, dist=DIST):
    origins = ADMIN_DEV | {"http://localhost:5173", "http://127.0.0.1:5173"}
    for var in ("CORS_ALLOWED_ORIGINS", "WEB_ORIGINS"):
        origins.update(v.strip().rstrip("/") for v in os.getenv(var, "").split(",")
                       if v.strip().rstrip("/") not in ("", "*"))
    app.add_middleware(CORSMiddleware, allow_origins=sorted(origins),
                       allow_methods=["GET", "POST", "PUT"], allow_headers=["*"])

    @app.get("/api/config/maps")
    def maps_config():
        # Public by design. Never forward server credentials or the full environment.
        key = os.getenv("GOOGLE_MAPS_BROWSER_KEY", "").strip()
        return JSONResponse({"browserKey": key or None},
                            headers={"Cache-Control": "no-store"})

    @app.get("/api/admin/calendars/{year}")
    def get_calendar(year: int, request: Request):
        _check_editor(request, year)
        try:
            source = calendar_source()
            if source == "supabase":
                rows = database().table("annual_calendars").select("document").eq("year", year).execute().data
                doc = rows[0]["document"] if rows else None
            else:
                path = calendar_directory() / f"{year}.json"
                doc = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
            if doc is not None:
                validate_calendar(doc, year)
        except Exception as exc:
            logger.error("Calendar lookup failed for %s (%s)", year, type(exc).__name__)
            raise HTTPException(503, "저장된 달력을 읽을 수 없습니다. 저장소와 달력 형식을 확인하세요.") from exc
        if doc is None:
            raise HTTPException(404, f"{year}년 관리자 달력이 저장되지 않았습니다.")
        return {"year": year, "document": doc, "source": source}

    @app.put("/api/admin/calendars/{year}")
    def save_calendar(year: int, body: dict, request: Request):
        _check_editor(request, year)
        try:
            validate_calendar(body, year)
            if len(json.dumps(body, ensure_ascii=False, allow_nan=False).encode()) > 1_000_000:
                raise ValueError("달력은 1MB 이하로 입력하세요.")
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            raise HTTPException(422, f"달력 검증 실패 · {exc}") from exc
        try:
            source = calendar_source()
            if source == "supabase":
                result = database().table("annual_calendars").upsert(
                    {"year": year, "document": body, "updated_at": datetime.now(timezone.utc).isoformat()},
                    on_conflict="year",
                ).execute()
                if not result.data or result.data[0].get("document") != body:
                    raise RuntimeError("Calendar upsert was not confirmed")
            else:
                _write_file(year, body)
        except Exception as exc:
            logger.error("Calendar save failed for %s (%s)", year, type(exc).__name__)
            raise HTTPException(503, "달력 저장을 확인하지 못했습니다. CALENDAR_SOURCE, annual_calendars 테이블 및 쓰기 권한을 확인하세요.") from exc
        return {"year": year, "saved": True, "source": source}

    @app.get("/", include_in_schema=False)
    def home():
        return RedirectResponse("/user/" if (dist / "user/index.html").is_file() else "/docs")

    for name in ("user", "admin"):
        path = dist / name
        if (path / "index.html").is_file():
            if name == "user" and (path / "main.dart.js").is_file():
                try:
                    check_bundle(path)
                except UnsafeBundle as exc:
                    logger.error("%s", exc)

                    @app.get("/user/{resource:path}", include_in_schema=False)
                    def rebuild_required(resource: str):
                        raise HTTPException(503, "사용자 웹을 다시 빌드하세요. python build_web.py --user-only")

                    continue
            app.mount("/" + name, StaticFiles(directory=path, html=True), name=name)
