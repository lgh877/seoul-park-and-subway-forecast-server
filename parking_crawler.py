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
        headers = [re.sub(r"\s+", "", tag.get_text(strip=True)) for tag in table.select("thead th")]
        rows = table.select("tbody tr")
        tags = ["td"]
        if not headers:
            # Older markup may omit thead/tbody and use th for row names.
            rows = table.select("tr")
            if not rows:
                continue
            headers = [re.sub(r"\s+", "", tag.get_text(strip=True)) for tag in rows[0].find_all(["th", "td"], recursive=False)]
            rows = rows[1:]
            tags = ["td", "th"]
        if "주차가능대수" not in headers:
            continue
        index = headers.index("주차가능대수")
        for tr in rows:
            cells = [cell.get_text(" ", strip=True) for cell in tr.find_all(tags, recursive=False)]
            if len(cells) <= index:
                continue
            compact = [re.sub(r"\s+", "", value) for value in cells]
            lot = LOTS.get(compact[0].replace("제", ""))
            if lot is None:
                continue
            if lot in found:
                raise ValueError(f"중복 행 {lot}")
            number = compact[index].removesuffix("대")
            value = int(number.replace(",", "")) if re.fullmatch(r"\d+|\d{1,3}(,\d{3})+", number) else None
            found[lot] = dict(lot_id=lot, checked_at=seen.isoformat(), source_time=stamp.isoformat(),
                              available_spaces=value, raw_value=cells[index], source="portal")
        break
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
    now = datetime.now(KST)
    slot = slot_of(now)
    if now - slot > WINDOW:
        next_slot = slot + timedelta(minutes=30)
        logging.warning("수집 시작 지연: now=%s slot=%s; 누락 시각은 소급 저장하지 않고 %s까지 대기", now, slot, next_slot)
        time.sleep(max(0, (next_slot - now).total_seconds()))
        if datetime.now(KST) < next_slot:
            raise RuntimeError("다음 수집 기준시각에 아직 도달하지 않았습니다.")
        slot = next_slot
    logging.info("수집 시작: now=%s slot=%s deadline=%s", datetime.now(KST), slot, slot + WINDOW)
    done = set()
    for i in range(attempts):
        if datetime.now(KST)-slot > WINDOW:
            logging.warning("수집 마감 초과: now=%s deadline=%s", datetime.now(KST), slot + WINDOW)
            break
        try:
            rows, seen = fetch()
            if not timedelta(0) <= seen-slot <= WINDOW:
                logging.warning("응답 시각 범위 초과: seen=%s slot=%s", seen, slot)
                break
            logging.info("포털 관측: %s", rows)
            batch = [dict(r, ts=slot.isoformat()) for r in rows if r["lot_id"] not in done]
            if batch:
                changed = save(db, batch)
                done.update(r["lot_id"] for r in batch if r["available_spaces"] is not None)
                print(slot, "신규·보완", changed, "유효 관측", sorted(done))
            if done == set(LOTS.values()):
                return
        except Exception as exc:
            logging.warning("시도 %d 실패 (%s): %s", i+1, type(exc).__name__, exc)
        if i+1 < attempts and datetime.now(KST)+timedelta(seconds=50) <= slot+WINDOW:
            time.sleep(50)
        else:
            break
    raise RuntimeError(f"{slot} 수집 지연 또는 누락 {sorted(set(LOTS.values()) - done)}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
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
