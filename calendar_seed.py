"""Register reviewed local calendars without overwriting administrator data."""
import json
import logging
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from calendar_utils import ROOT, validate_calendar

logger = logging.getLogger(__name__)


def seed_missing_calendars(database, now=None, directory=None):
    kst = ZoneInfo("Asia/Seoul")
    now = datetime.now(kst) if now is None else now
    if now.tzinfo is None:
        raise ValueError("Timezone-aware datetime required")
    year = now.astimezone(kst).year
    directory = Path(directory or os.getenv("CALENDAR_DIR", str(ROOT)))
    years = (year - 1, year, year + 1)
    rows = database.table("annual_calendars").select("year").in_("year", list(years)).execute().data
    existing = {row["year"] for row in rows}
    pending = []
    for y in years:
        if y in existing:
            continue
        path = directory / f"{y}.json"
        if not path.exists():
            path = ROOT / f"line2_seed_{y}.json"
        if not path.exists():
            logger.warning("%s년 달력 미등록: 관리자 입력 필요", y)
            continue
        document = json.loads(path.read_text(encoding="utf-8"))
        validate_calendar(document, y)
        pending.append({"year": y, "document": document})
    if pending:
        # ON CONFLICT DO NOTHING also protects concurrent administrator writes.
        database.table("annual_calendars").upsert(
            pending, on_conflict="year", ignore_duplicates=True
        ).execute()
        logger.info("달력 초기 등록 요청: %s", [row["year"] for row in pending])
    return [row["year"] for row in pending]
