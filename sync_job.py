import logging
from main import (
    STATION_CONFIG,
    refresh_all_weather,
    sync_traffic_for_station,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("GitHubActionsSync")


def run_once() -> None:
    logger.info("=== [GitHub Actions] 기상 데이터 전체 갱신 시작 ===")
    refresh_all_weather()
    from kma_observations import sync_kma_observations
    sync_kma_observations()

    logger.info("=== [GitHub Actions] 도로 교통량 동기화 시작 ===")
    for group in STATION_CONFIG:
        sync_traffic_for_station(group, is_startup=True)

    logger.info("=== [GitHub Actions] 모든 동기화 완료 ===")


if __name__ == "__main__":
    run_once()
