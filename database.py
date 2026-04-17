import aiosqlite
from datetime import datetime, timezone

DB_PATH = "users.db"

class Database:
    def __init__(self, path: str = DB_PATH):
        self.path = path

    async def init_db(self):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS hunters (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    rank INTEGER,
                    reputation INTEGER,
                    signal REAL,
                    impact REAL,
                    profile_url TEXT,
                    twitter TEXT,
                    github TEXT,
                    linkedin TEXT,
                    is_verified BOOLEAN,
                    joined_at TEXT,
                    total_reports INTEGER DEFAULT 0,
                    streak INTEGER DEFAULT 0,
                    credits INTEGER DEFAULT 0,
                    score REAL DEFAULT 0.0,
                    scraped_at TEXT NOT NULL
                )
            """)
            await db.commit()

    async def save_hunters(self, users: list[dict]):
        scraped_at = datetime.now(timezone.utc).isoformat()
        async with aiosqlite.connect(self.path) as db:
            for user in users:
                await db.execute("""
                    INSERT INTO hunters
                        (username, rank, reputation, signal, impact, profile_url,
                         twitter, github, linkedin, is_verified,
                         joined_at, total_reports, streak, credits, score, scraped_at)
                    VALUES
                        (:username, :rank, :reputation, :signal, :impact, :profile_url,
                         :twitter, :github, :linkedin, :is_verified,
                         :joined_at, :total_reports, :streak, :credits, :score, :scraped_at)
                    ON CONFLICT(username) DO UPDATE SET
                        rank = excluded.rank,
                        reputation = excluded.reputation,
                        signal = excluded.signal,
                        impact = excluded.impact,
                        twitter = excluded.twitter,
                        github = excluded.github,
                        linkedin = excluded.linkedin,
                        is_verified = excluded.is_verified,
                        joined_at = excluded.joined_at,
                        total_reports = excluded.total_reports,
                        streak = excluded.streak,
                        credits = excluded.credits,
                        score = excluded.score,
                        scraped_at = excluded.scraped_at
                """, {**user, "scraped_at": scraped_at})
            await db.commit()

    async def get_all(self) -> list[dict]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM hunters ORDER BY score DESC") as cursor:
                rows = await cursor.fetchall()
                return [dict(row) for row in rows]