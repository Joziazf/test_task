from dataclasses import dataclass, field
from typing import List


@dataclass
class ScoringWeights:
    reputation_max: float = 40.0
    reputation_divisor: float = 1000.0

    signal_max: float = 20.0
    signal_multiplier: float = 10.0

    impact_max: float = 20.0
    impact_multiplier: float = 10.0

    reports_max: float = 10.0
    reports_divisor: float = 10.0

    streak_max: float = 5.0
    streak_divisor: float = 2.0

    verified_bonus: float = 5.0


@dataclass
class Config:
    LEADERBOARD_URL: str = "https://hackerone.com/leaderboard/reputation?year=2026&owasp=a1&country=US&assetType=WEB_APP&tab=bbp&userTypeTab=individual"
    HEADLESS: bool = True
    LIMIT: int = 5

    SCORING: ScoringWeights = field(default_factory=ScoringWeights)

    USER_AGENTS: List[str] = field(default_factory=lambda: [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/122 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/121 Safari/537.36",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
    ])


config = Config()