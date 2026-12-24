"""Read-only UI snapshots; HTTP handlers never perform database I/O."""
import asyncio
import copy
import logging
import math
import threading
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
logger = logging.getLogger(__name__)


def next_refresh(now):
    hour = now.replace(minute=0, second=0, microsecond=0)
    return next(t for t in (hour + timedelta(minutes=15),
                            hour + timedelta(minutes=45),
                            hour + timedelta(minutes=75)) if t > now)


def clean(value):
    try:
        number = float(value)
        return number if math.isfinite(number) and number >= 0 else None
    except (ValueError, TypeError, OverflowError):
        return None


class TrafficSnapshots:
    def __init__(self, config, database, expected, clock=None):
        self.config, self.database, self.expected = config, database, expected
        self.clock = clock or (lambda: datetime.now(KST))
        self.lock = threading.Lock()
        self.refresh_lock = threading.Lock()
        self.stop = asyncio.Event()
        self.last_refresh = None
        self.regions = {g: self.empty(g, "loading") for g in config}

    def empty(self, group, status):
        keys = self.config[group]["db_to_model_col"].values()
        return {"status": status, "timestamp": None, "last_refresh_at": None,
                "latest_traffic_sample": dict.fromkeys(keys),
                "data_quality": dict.fromkeys(keys, "missing")}

    def refresh(self):
        if not self.refresh_lock.acquire(blocking=False):
            return
        try:
            expected = self.expected(self.clock())
            for group, cfg in self.config.items():
                try:
                    mapping = cfg["db_to_model_col"]
                    rows = (self.database().table(cfg["traffic_table"])
                            .select(",".join(["ts", *mapping]))
                            .lte("ts", expected.isoformat())
                            .order("ts", desc=True).limit(1).execute().data)
                    result = self.empty(group, "empty")
                    if rows:
                        row = rows[0]
                        stamp = datetime.fromisoformat(row["ts"].replace("Z", "+00:00"))
                        if stamp.tzinfo is None:
                            raise ValueError("Timestamp must include timezone")
                        sample = {name: clean(row.get(col)) for col, name in mapping.items()}
                        result.update(status="ready", timestamp=stamp.astimezone(KST).isoformat(),
                                      latest_traffic_sample=sample,
                                      data_quality={k: "missing" if v is None else "unknown" for k, v in sample.items()})
                    result["last_refresh_at"] = self.clock().isoformat()
                    with self.lock:
                        self.regions[group] = result
                        self.last_refresh = result["last_refresh_at"]
                except Exception:
                    logger.warning("UI traffic refresh failed: %s", group, exc_info=True)
                    with self.lock:
                        self.regions[group]["status"] = "error"
        finally:
            self.refresh_lock.release()

    async def run(self):
        # One dedicated loop: startup and scheduled refresh cannot overlap.
        while not self.stop.is_set():
            deadline = next_refresh(self.clock())
            await asyncio.to_thread(self.refresh)
            now = self.clock()
            # Skip slots missed during a slow refresh, rather than queueing work.
            if deadline <= now:
                deadline = next_refresh(now)
            try:
                await asyncio.wait_for(self.stop.wait(), (deadline - now).total_seconds())
            except asyncio.TimeoutError:
                pass

    def snapshot(self):
        now = self.clock()
        expected = self.expected(now)
        with self.lock:
            regions = copy.deepcopy(self.regions)
            last = self.last_refresh
        for region in regions.values():
            stamp = region["timestamp"]
            region["stale"] = (region["status"] != "ready" or stamp is None or
                               datetime.fromisoformat(stamp) < expected)
            region["expected_timestamp"] = expected.isoformat()
        states = {r["status"] for r in regions.values()}
        status = next(iter(states)) if len(states) == 1 else "partial"
        return {"status": status, "last_refresh_at": last,
                "next_refresh_at": next_refresh(now).isoformat(),
                "unit": "vehicles/hour", "regions": regions}
