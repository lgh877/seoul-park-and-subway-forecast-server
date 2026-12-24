"""Repair invalid traffic cells after all OpenAPI retry attempts."""
import logging
import math

logger = logging.getLogger(__name__)


def positive(value):
    try:
        return math.isfinite(float(value)) and float(value) > 0
    except (TypeError, ValueError, OverflowError):
        return False


def repair_traffic_rows(hours, rows, mapping, fetched_at_fallback, fetched_at):
    """Return changed rows and count of hours still incomplete.

    Forward fill uses only original positive observations, never chained
    synthetic values. The supplied hours must be consecutive and sorted.
    """
    last = {}
    changed = []
    unresolved = 0
    for i, ts in enumerate(hours):
        original = rows.get(ts, {})
        row = {"ts": ts.isoformat(), "fetched_at": fetched_at}
        modified = False
        for col, model_col in mapping.items():
            value = original.get(col)
            if positive(value):
                last[col] = (i, float(value))
            else:
                previous = last.get(col)
                if previous is not None and i - previous[0] <= 4:
                    candidate = previous[1]
                else:
                    try:
                        candidate = fetched_at_fallback(ts, model_col)
                    except Exception as exc:
                        logger.warning("Traffic fallback failed for %s %s: %s", ts, col, exc)
                        candidate = None
                if positive(candidate):
                    value = round(float(candidate), 1)
                    if positive(value):
                        modified = True
                    else:
                        value = original.get(col)
            row[col] = float(value) if positive(value) else None
        if any(not positive(row[col]) for col in mapping):
            unresolved += 1
        if modified:
            changed.append(row)
    return changed, unresolved
