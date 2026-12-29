from beanie import Document, Indexed
from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class OpponentAdjustments(BaseModel):
    aerial_buff_player: Optional[str] = None
    pressing_modifier: float = 1.0
    defensive_line: str = "normal"


class OpponentState(Document):
    world_id: Indexed(str) = "legacy"
    match_id: Optional[str] = None
    team_id: str
    team_name: str
    original_play_style: str
    current_play_style: str
    changed_at_halftime: bool = False
    halftime_score: Optional[dict] = None
    adjustments: OpponentAdjustments = OpponentAdjustments()
    updated_at: datetime = datetime.utcnow()

    class Settings:
        name = "opponent_state"
