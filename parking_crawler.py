"""One collection per invocation. Run independently of FastAPI and joblib."""
import argparse
import logging
import re
import time
from datetime import datetime, timedelta

import requests
from bs4 import BeautifulSoup

from parking_data import KST, LOTS, client, read_csv, save, slot_of

PORTAL = "https://www.ihangangpark.kr/parking/region/region8"
WINDOW = timedelta(minutes=10)


def parse(html, seen):
    doc = BeautifulSoup(html, "html.parser")
    tag = doc.select_one(".time-tit + .time-txt")
    if not tag:
        raise ValueError("정보제공시간 누락")
    clock = datetime.strptime(tag.get_text(" ", strip=True).upper(), "%I:%M:%S %p KST")
    stamp = seen.replace(hour=clock.hour, minute=clock.minute, second=clock.second, microsecond=0)
    stamp = min((stamp + timedelta(days=d) for d in (-1, 0, 1)), key=lambda t: abs(t-seen))
    if not -timedelta(minutes=1) <= seen-stamp <= WINDOW:
        raise ValueError("원본 정보제공시간 지연 또는 오류")
    found = {}
    for table in doc.select("table"):
        index = None
        for tr in table.select("tr"):
            cells = [cell.get_text(" ", strip=True) for cell in tr.find_all(["td", "th"], recursive=False)]
            compact = [re.sub(r"\s+", "", s) for s in cells]
            if "주차가능대수" in compact:
                index = compact.index("주차가능대수")
            elif index is not None and len(cells) > index:
                lot = LOTS.get(compact[0].replace("제", ""))
                if lot is None:
                    continue
                if lot in found:
                    raise ValueError(f"중복 행 {lot}")
                number = compact[index].removesuffix("대")
                value = int(number.replace(",", "")) if re.fullmatch(r"\d+|\d{1,3}(,\d{3})+", number) else None
                found[lot] = dict(lot_id=lot, checked_at=seen.isoformat(), source_time=stamp.isoformat(),
                                  available_spaces=value, raw_value=cells[index], source="portal")
    if not found:
        raise ValueError("주차장 표 누락")
    return list(found.values())


def fetch():
    response = requests.get(
        PORTAL,
        timeout=(5, 15),
        headers={
            "User-Agent": "Mozilla/5.0",
            "Cache-Control": "no-cache"
        },
        verify=False
    )
    response.raise_for_status()
    if int(response.headers.get("Age", 0)) > 600:
        raise ValueError("포털 응답 캐시 만료")
    seen = datetime.now(KST)
    return parse(response.content.decode("utf-8"), seen), seen


def collect(db, attempts=10):
    slot = slot_of(datetime.now(KST))
    done = set()
    for i in range(attempts):
        if datetime.now(KST)-slot > WINDOW:
            break
        try:
            rows, seen = fetch()
            if not timedelta(0) <= seen-slot <= WINDOW:
                break
            batch = [dict(r, ts=slot.isoformat()) for r in rows if r["lot_id"] not in done]
            if batch:
                changed = save(db, batch)
                done.update(r["lot_id"] for r in batch if r["available_spaces"] is not None)
                print(slot, "신규·보완", changed, "유효 관측", sorted(done))
            if done == set(LOTS.values()):
                return
        except Exception as exc:
            logging.warning("시도 %d 실패 (%s)", i+1, type(exc).__name__)
        if i+1 < attempts and datetime.now(KST)+timedelta(seconds=50) <= slot+WINDOW:
            time.sleep(50)
        else:
            break
    raise RuntimeError(f"{slot} 수집 지연 또는 누락 {sorted(set(LOTS.values()) - done)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["probe", "collect", "import"])
    parser.add_argument("csv", nargs="?")
    args = parser.parse_args()
    if args.action == "probe":
        rows, _ = fetch()
        print(rows)
        if len(rows) != 2 or any(r["available_spaces"] is None for r in rows):
            raise SystemExit("일부 관측 누락")
    elif args.action == "import":
        if not args.csv:
            parser.error("CSV 경로 필요")
        print("신규·보완", save(client(), read_csv(args.csv)))
    else:
        collect(client())
