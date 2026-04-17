import asyncio
import argparse
import json
import logging
from config import config
from scraper import HackerOneScraper
from database import Database

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger(__name__)


def log_top_hunters(users: list[dict], top_n: int = 3) -> None:
    sorted_users = sorted(users, key=lambda u: u.get("score", 0.0), reverse=True)
    logger.info(f"--- Топ {min(top_n, len(sorted_users))} пользователей по Score ---")
    for i, user in enumerate(sorted_users[:top_n], start=1):
        logger.info(
            f"#{i} {user['username']} | "
            f"score={user.get('score', 0.0)} | "
            f"rep={user['reputation']} | "
            f"signal={user['signal']} | "
            f"impact={user['impact']} | "
            f"reports={user['total_reports']} | "
            f"streak={user['streak']} | "
            f"verified={user['is_verified']}"
        )


async def main(limit: int):
    logger.info("Запускаю сбор данных с HackerOne...")

    db = Database()
    await db.init_db()

    scraper = HackerOneScraper(limit=limit)
    users = await scraper.run()

    if users:
        await db.save_hunters(users)
        logger.info(f"Сохранил {len(users)} пользователей в базу")

        with open("users.json", "w", encoding="utf-8") as f:
            json.dump(
                sorted(users, key=lambda u: u.get("score", 0.0), reverse=True),
                f, indent=2, ensure_ascii=False
            )
        logger.info("Данные также сохранил в users.json")

        log_top_hunters(users)
    else:
        logger.warning("Ничего не удалось собрать")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=config.LIMIT)
    args = parser.parse_args()

    try:
        asyncio.run(main(args.limit))
    except KeyboardInterrupt:
        logger.info("Остановлено пользователем")
    except Exception as e:
        logger.exception("Что-то пошло не так")