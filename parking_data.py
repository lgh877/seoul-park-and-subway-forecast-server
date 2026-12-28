"""Shared collection and history I/O. Does not load the forecast service."""
import csv
import os
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
TABLE = "parking_observations"
LOTS = {"여의도1주차장": "yeouido_1", "여의도3주차장": "yeouido_3"}


def client():
    from dotenv import load_dotenv
    from supabase import create_client, ClientOptions
    load_dotenv()
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"],
                         options=ClientOptions(postgrest_client_timeout=12))


def dt(s, seed=False):
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.tzinfo is None:
        if not seed:
            raise ValueError("시각에 +09:00 또는 Z가 필요합니다.")
        return t.replace(tzinfo=KST)
    return t.astimezone(KST)


def slot_of(t):
    return t.replace(minute=t.minute // 30 * 30, second=0, microsecond=0)


def save(db, rows):
    return sum(db.rpc("save_yeouido_parking", {"observations": rows[i:i+300]}).execute().data
               for i in range(0, len(rows), 300))


def history(db, lot, now, latest=False):
    rows = []
    cursor = now - timedelta(days=56)
    while cursor <= now:
        page = (db.table(TABLE).select("ts,checked_at,available_spaces")
                .eq("lot_id", lot).gte("ts", cursor.isoformat()).lte("ts", now.isoformat())
                .lte("checked_at", now.isoformat()).not_.is_("available_spaces", "null")
                .order("ts", desc=latest).limit(1 if latest else 900).execute().data)
        if not page:
            break
        rows.extend(dict(slot=r["ts"], seen=r["checked_at"], available=r["available_spaces"])
                    for r in page)
        if latest:
            break
        cursor = dt(page[-1]["ts"]) + timedelta(minutes=30)
    return rows


def read_csv(path):
    records = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        seed = "입력값" in (reader.fieldnames or [])
        for r in reader:
            name = (f"여의도{r['주차장']}주차장" if seed else
                    ''.join(r["주차장명"].split()).replace("제", ""))
            if name not in LOTS:
                continue
            slot = dt(r["수집기준시각"], seed)
            checked = dt(r["확인시각" if seed else "조회시각"], seed)
            if slot_of(slot) != slot:
                raise ValueError(f"30분 단위가 아닌 시각 {slot}")
            if not seed and abs(checked-slot) > timedelta(minutes=10):
                continue
            value = r["입력값" if seed else "주차가능대수"].strip()
            if not value:
                continue
            count = float(value)
            if not count.is_integer() or count < 0:
                raise ValueError(f"잘못된 주차 가능 대수 {value}")
            source = ("seed_crawl" if r.get("입력출처") == "크롤링" else "seed") if seed else "csv"
            stamp = r.get("정보제공시간")
            key = LOTS[name], slot
            if key in records and source != "seed_crawl":
                continue
            records[key] = dict(lot_id=key[0], ts=slot.isoformat(), checked_at=checked.isoformat(),
                                available_spaces=int(count), source=source,
                                source_time=dt(stamp, seed).isoformat() if stamp else None,
                                raw_value=r.get("사이트표시값") or r.get("원본입력값"))
    if not records:
        raise ValueError("유효한 여의도 1·3주차장 관측이 없습니다.")
    return list(records.values())
