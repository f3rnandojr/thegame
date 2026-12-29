from beanie import Document, Indexed
from typing import Optional
from datetime import datetime


class UserTeam(Document):
    world_id: Indexed(str) = "legacy"
    team_id: str
    selected_strategy: Optional[str] = None
    selected_formation: Optional[str] = None
    attacking_focus: str = "mixed"
    marking_style: str = "normal"
    updated_at: datetime = datetime.utcnow()

    class Settings:
        name = "user_team"
