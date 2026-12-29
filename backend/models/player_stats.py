from beanie import Document, Indexed
from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class MatchEntry(BaseModel):
    match_id: str
    season: Optional[int] = None
    opponent: str
    date: datetime
    rating: float = 6.0
    goals: int = 0
    assists: int = 0
    tackles: int = 0
    fouls: int = 0
    yellow_card: bool = False
    red_card: bool = False
    passes_attempted: int = 0
    passes_completed: int = 0
    pass_accuracy: float = 0.0
    minutes_played: int = 90
    saves: int = 0
    goals_conceded: int = 0
    clean_sheet: bool = False
    penalties_saved: int = 0
    penalties_scored: int = 0
    penalties_missed: int = 0


class SeasonStats(BaseModel):
    matches_played: int = 0
    minutes_played: int = 0
    goals: int = 0
    assists: int = 0
    rating_average: float = 0.0
    rating_last_match: float = 0.0
    tackles_completed: int = 0
    fouls_committed: int = 0
    yellow_cards: int = 0
    red_cards: int = 0
    passes_attempted: int = 0
    passes_completed: int = 0
    pass_accuracy: float = 0.0
    shots: int = 0
    saves: int = 0
    goals_conceded: int = 0
    clean_sheets: int = 0
    save_percentage: float = 0.0
    penalties_saved: int = 0
    penalties_scored: int = 0
    penalties_missed: int = 0


class PlayerStats(Document):
    world_id: Indexed(str) = "legacy"
    player_id: Optional[str] = None
    player_name: str
    current_team_id: Optional[str] = None
    position: Optional[str] = None
    tactical_role: Optional[str] = None
    season_stats: SeasonStats = SeasonStats()
    match_history: list[MatchEntry] = []
    updated_at: datetime = datetime.utcnow()

    class Settings:
        name = "player_stats"
