import logging
import os
from calendar_cleanup import prune_expired_calendars
from calendar_seed import seed_missing_calendars
from main import (
    STATION_CONFIG,
    get_supabase,
    refresh_all_weather,
    sync_traffic_for_station,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("GitHubActionsSync")


def run_once() -> None:
    logger.info("=== [GitHub Actions] 기상 데이터 전체 갱신 시작 ===")
    refresh_all_weather()

    logger.info("=== [GitHub Actions] 도로 교통량 동기화 시작 ===")
    for group in STATION_CONFIG:
        sync_traffic_for_station(group, is_startup=True)

    if os.getenv("CALENDAR_SOURCE", "file") == "supabase":
        logger.info("=== [GitHub Actions] 만료 달력 정리 ===")
        database = get_supabase()
        seed_missing_calendars(database)
        prune_expired_calendars(database)
        logger.info("만료 달력 정리 완료 (직전 연도 및 이후 유지)")

    logger.info("=== [GitHub Actions] 모든 동기화 완료 ===")


if __name__ == "__main__":
    run_once()
