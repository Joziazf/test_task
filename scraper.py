import random
import asyncio
import json
import re
import logging
from datetime import datetime
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError
from config import config

logger = logging.getLogger(__name__)


def calculate_score(user: dict) -> float:
    w = config.SCORING
    score = 0.0
    score += min(user.get("reputation", 0) / w.reputation_divisor, w.reputation_max)
    score += min(user.get("signal", 0) * w.signal_multiplier, w.signal_max)
    score += min(user.get("impact", 0) * w.impact_multiplier, w.impact_max)
    score += min(user.get("total_reports", 0) / w.reports_divisor, w.reports_max)
    score += min(user.get("streak", 0) / w.streak_divisor, w.streak_max)
    score += w.verified_bonus if user.get("is_verified") else 0.0
    return round(score, 2)


class HackerOneScraper:
    def __init__(self, limit: int = 10):
        self.collected_users = []
        self.seen = set()
        self.limit = limit

    async def scrape_profile(self, page, user_data):
        username = user_data['username']
        logger.debug(f"Начинаю скрапинг для {username}")

        try:
            response = await page.goto(f"https://hackerone.com/{username}.json", wait_until="domcontentloaded", timeout=15000)
            if response and response.status == 200:
                data = await response.json()

                joined = data.get("created_at", "")
                if joined:
                    try:
                        dt = datetime.fromisoformat(joined.replace("Z", "+00:00"))
                        user_data['joined_at'] = dt.strftime("%B %Y")
                    except ValueError:
                        user_data['joined_at'] = joined[:10]

        except PlaywrightTimeoutError:
            logger.warning(f"Таймаут json {username}")
        except json.JSONDecodeError:
            logger.error(f"Не удалось прочитать {username}.json эндпоинт")
        except Exception as e:
            logger.error(f"Ошибка API {username}: {e}")

        async def handle_response(response):
            if "graphql" in response.url and response.status == 200:
                try:
                    if "application/json" in response.headers.get("content-type", ""):
                        data = await response.json()

                        user_node = data.get("data", {}).get("user", {})
                        if user_node:
                            stats = user_node.get("statistics_snapshot")
                            if stats:
                                if stats.get("reputation") and user_data['reputation'] == 0:
                                    user_data['reputation'] = stats.get("reputation")

                except json.JSONDecodeError:
                    pass
                except Exception as e:
                    logger.debug(f"Не вытащил GraphQL у {username}: {e}")

        page.on("response", handle_response)

        try:
            await page.goto(user_data['profile_url'], wait_until="networkidle", timeout=25000)
            await asyncio.sleep(2)
        except PlaywrightTimeoutError:
            logger.warning(f"Долго грузится страница {username}")
        finally:
            page.remove_listener("response", handle_response)

        try:
            verified_badge = page.locator('svg title:has-text("verified badge")')
            if await verified_badge.count() > 0:
                user_data['is_verified'] = True
        except Exception as e:
            logger.debug(f"Ошибка парсинга верификации {username}: {e}")

        try:
            tw_loc = page.locator('.spec-twitter-handle')
            if await tw_loc.count() > 0:
                user_data['twitter'] = await tw_loc.first.get_attribute('href')

            gh_loc = page.locator('.spec-github-handle')
            if await gh_loc.count() > 0:
                user_data['github'] = await gh_loc.first.get_attribute('href')

            li_loc = page.locator('div[class*="Spacing-module_mt-spacing"] a[href*="linkedin.com"]')
            if await li_loc.count() > 0:
                user_data['linkedin'] = await li_loc.first.get_attribute('href')
        except Exception as e:
            logger.debug(f"Ошибка парсинга социальных сетей {username}: {e}")

        try:
            thanks_loc = page.locator('.profile-metric__item:has-text("Thanks received") .daisy-h4')
            if await thanks_loc.count() > 0:
                credits_text = await thanks_loc.first.inner_text()
                user_data['credits'] = int(credits_text.replace(',', ''))
        except Exception as e:
            logger.debug(f"Ошибка парсинга Credits {username}: {e}")

        try:
            reports_loc = page.locator('.profile-metric__item:has-text("Vulnerabilities found") .daisy-h4')
            if await reports_loc.count() > 0:
                reports_text = await reports_loc.first.inner_text()
                user_data['total_reports'] = int(reports_text.replace(',', ''))
        except Exception as e:
            logger.debug(f"Ошибка парсинга кол-ва отчётов {username}: {e}")

        try:
            streak_loc = page.locator('h2', has_text=re.compile(r'months? streak', re.IGNORECASE))
            if await streak_loc.count() > 0:
                text = await streak_loc.first.inner_text()
                match = re.search(r'(\d+)', text)
                if match:
                    user_data['streak'] = int(match.group(1))
        except Exception as e:
            logger.debug(f"Ошибка парсинга streak{username}: {e}")

        try:
            helper_texts = await page.locator('.daisy-helper-text').all_inner_texts()
            for text in helper_texts:
                text = text.strip()
                if text.startswith("Joined "):
                    user_data['joined_at'] = text.replace("Joined ", "").strip()
                    break
        except Exception as e:
            logger.debug(f"Ошибка парсинга даты регистрации {username}: {e}")

        user_data['score'] = calculate_score(user_data)

        logger.info(
            f"Собрал {username}: "
            f"rep={user_data['reputation']} "
            f"reports={user_data['total_reports']} "
            f"streak={user_data['streak']} "
            f"joined={user_data['joined_at']} "
            f"score={user_data['score']}"
        )

    async def run(self):
        logger.info(f"Открытие браузера. Headless: {config.HEADLESS}")
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=config.HEADLESS,
                args=["--no-sandbox", "--disable-blink-features=AutomationControlled", "--disable-dev-shm-usage"]
            )
            context = await browser.new_context(
                user_agent=random.choice(config.USER_AGENTS),
                viewport={"width": 1280, "height": 800},
                locale="en-US"
            )
            await context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

            page = await context.new_page()

            try:
                logger.info(f"Открытие лидерборда {config.LEADERBOARD_URL}")
                await page.goto(config.LEADERBOARD_URL, wait_until="domcontentloaded", timeout=60000)
            except PlaywrightTimeoutError:
                logger.error("Долго грузился лидерборд")
                await browser.close()
                return []

            desktop_table = page.locator('.hidden.sm\\:block [data-testid="table"]')

            try:
                await desktop_table.locator('[role="row"]:has([role="cell"])').first.wait_for(timeout=15000)
            except PlaywrightTimeoutError:
                logger.error("Ошибка загрузки. Сохранение скриншота")
                await page.screenshot(path="debug_leaderboard.png")

            await asyncio.sleep(3)

            for _ in range(3):
                await page.mouse.wheel(0, 2000)
                await asyncio.sleep(1)

            rows = desktop_table.locator('[role="row"]')
            row_count = await rows.count()

            logger.info(f"Найдено {row_count} строчек в таблице")

            temp = []

            for i in range(row_count):
                if len(temp) >= self.limit:
                    break

                row = rows.nth(i)
                cells = row.locator('[role="cell"]')

                cell_count = await cells.count()
                if cell_count < 4:
                    continue

                try:
                    username_link = cells.nth(0).locator('a.daisy-link')
                    username = await username_link.inner_text()
                    username = username.strip()

                    if not username or username in self.seen:
                        continue

                    rep_text = await cells.nth(1).inner_text()
                    reputation = int(rep_text.replace(',', ''))

                    signal_text = await cells.nth(2).inner_text()
                    signal = float(signal_text) if signal_text.replace('.', '', 1).isdigit() else 0.0

                    impact_text = await cells.nth(3).inner_text()
                    impact = float(impact_text) if impact_text.replace('.', '', 1).isdigit() else 0.0

                    self.seen.add(username)
                    temp.append({
                        "username": username,
                        "rank": len(temp) + 1,
                        "reputation": reputation,
                        "signal": signal,
                        "impact": impact,
                        "profile_url": f"https://hackerone.com/{username}",
                        "twitter": "",
                        "github": "",
                        "linkedin": "",
                        "is_verified": False,
                        "joined_at": "Unknown",
                        "total_reports": 0,
                        "streak": 0,
                        "credits": 0,
                        "score": 0.0,
                    })
                except Exception as e:
                    logger.debug(f"Ошибка парсинга строки {i}: {e}")
                    continue

            logger.info(f"Собрано {len(temp)} пользователей")

            for i, user in enumerate(temp):
                logger.info(f"Скрапинг профиля {i+1}/{len(temp)}: {user['username']}")
                await self.scrape_profile(page, user)
                self.collected_users.append(user)

                delay = random.uniform(1.0, 2.0) if random.random() > 0.2 else random.uniform(3.0, 4.0)
                await asyncio.sleep(delay)

            await browser.close()
            logger.info("Закрытие браузера")
            return self.collected_users