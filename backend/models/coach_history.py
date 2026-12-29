from datetime import datetime
from typing import Optional

from beanie import Document, Indexed
from pydantic import Field


class CoachHistory(Document):
    world_id: Indexed(str) = "legacy"
    team_id: str
    team_name: str
    previous_coach_id: Optional[str] = None
    previous_coach_name: Optional[str] = None
    new_coach_id: Optional[str] = None
    new_coach_name: Optional[str] = None
    reason: str
    round_number: Optional[int] = None
    season: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Settings:
        name = "coach_history"
