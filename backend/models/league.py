from datetime import datetime
from typing import Optional
from beanie import Document, Indexed
from pydantic import BaseModel


class LeagueMatch(BaseModel):
    home_team_id:   str
    away_team_id:   str
    match_id:       Optional[str] = None
    played:         bool = False
    scheduled_date: datetime


class Round(BaseModel):
    round_number: int
    matches:      list[LeagueMatch]
    status:       str = "scheduled"  # "scheduled"|"played"


class League(Document):
    world_id:   Indexed(str) = "legacy"
    name:       str
    season:     str          # "2026-27"
    country:    str
    division:   int          # 1=primeira divisão, 2=segunda
    teams:      list[str]    # team_ids
    rounds:     list[Round] = []
    status:     str = "scheduled"  # "scheduled"|"active"|"finished"
    created_at: datetime = datetime.utcnow()

    class Settings:
        name = "leagues"
