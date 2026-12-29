"""Flutter front ends and the local, token-free calendar editor."""
import json
import logging
import os
import re
import tempfile
from datetime import datetime, timezone
from ipaddress import ip_address
from pathlib import Path

from starlette.datastructures import MutableHeaders
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from web_bundle_check import UnsafeBundle, check_bundle
from web_cache import UserStaticFiles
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


def _check_year(year):
    if not 1900 <= year <= 2200:
        raise HTTPException(422, "연도는 1900~2200 범위여야 합니다.")


ADMIN_DEV = {"http://localhost:5174", "http://127.0.0.1:5174"}


class LocalManagement:
    """Protect static assets and FastAPI's built-in routes before routing."""
    def __init__(self, app, paths):
        self.app = app
        self.paths = tuple(path.rstrip("/") for path in paths if path)

    @staticmethod
    def direct(request):
        try:
            if not request.client or not ip_address(request.client.host).is_loopback:
                return False
        except ValueError:
            return False
        headers = request.headers
        hosts = headers.getlist("host")
        if len(hosts) != 1 or not re.fullmatch(
            r"(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?", hosts[0], re.I
        ):
            return False
        # cloudflared can connect from loopback even for remote callers.
        if any(k.startswith(("cf-", "x-forwarded-")) or
               k in {"forwarded", "via", "x-real-ip"} for k in headers):
            return False
        origins = headers.getlist("origin")
        if not origins:
            return True
        allowed = {f"{request.scope['scheme']}://{hosts[0]}"}
        if request.scope["path"].startswith("/api/admin/"):
            allowed.update(ADMIN_DEV)
            if request.method == "OPTIONS":
                allowed.update({"http://127.0.0.1:5173", "http://localhost:5173"})
        return len(origins) == 1 and origins[0] in allowed

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            path = scope["path"]
            root = scope.get("root_path", "").rstrip("/")
            if root and path.startswith(root + "/"):
                path = path[len(root):]
            if any(path == p or path.startswith(p + "/") for p in self.paths):
                if not self.direct(Request(scope)):
                    response = JSONResponse(
                        {"detail": "서버 PC에서 로컬 주소로 직접 접속하세요."},
                        status_code=403, headers={"Cache-Control": "no-store"},
                    )
                    return await response(scope, receive, send)
                original = send

                async def no_store(message):
                    if message["type"] == "http.response.start":
                        MutableHeaders(scope=message)["Cache-Control"] = "no-store"
                    await original(message)

                send = no_store
        await self.app(scope, receive, send)


def install_web(app: FastAPI, database, dist=DIST):
    origins = ADMIN_DEV | {"http://localhost:5173", "http://127.0.0.1:5173"}
    for var in ("CORS_ALLOWED_ORIGINS", "WEB_ORIGINS"):
        origins.update(v.strip().rstrip("/") for v in os.getenv(var, "").split(",")
                       if v.strip().rstrip("/") not in ("", "*"))
    app.add_middleware(CORSMiddleware, allow_origins=sorted(origins),
                       allow_methods=["GET", "POST", "PUT"], allow_headers=["*"])

    app.add_middleware(LocalManagement, paths=(
        "/admin", "/api/admin", app.docs_url, app.redoc_url,
        app.openapi_url, app.swagger_ui_oauth2_redirect_url,
    ))

    @app.get("/api/config/maps")
    def maps_config():
        # Public by design. Never forward server credentials or the full environment.
        key = os.getenv("GOOGLE_MAPS_BROWSER_KEY", "").strip()
        return JSONResponse({"browserKey": key or None},
                            headers={"Cache-Control": "no-store"})

    @app.get("/api/admin/calendars/{year}")
    def get_calendar(year: int):
        _check_year(year)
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
    def save_calendar(year: int, body: dict):
        _check_year(year)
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
            static = UserStaticFiles if name == "user" else StaticFiles
            app.mount("/" + name, static(directory=path, html=True), name=name)
