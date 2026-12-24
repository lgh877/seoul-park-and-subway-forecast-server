"""Prune expired administrator calendars, retaining previous/current/future years."""
from datetime import datetime
from zoneinfo import ZoneInfo


def prune_expired_calendars(database, now=None):
    kst = ZoneInfo("Asia/Seoul")
    now = datetime.now(kst) if now is None else now
    if now.tzinfo is None:
        raise ValueError("Timezone-aware datetime required")
    cutoff = now.astimezone(kst).year - 1
    return database.table("annual_calendars").delete().lt("year", cutoff).execute()
