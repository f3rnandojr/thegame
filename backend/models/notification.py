from beanie import Document, Indexed
from datetime import datetime
from typing import Any


class Notification(Document):
    world_id: Indexed(str) = "legacy"
    team_id: str
    title: str
    content: str
    type: str = "sponsorship_proposal"
    status: str = "PENDING"
    created_at_round: int
    expires_at_round: int
    payload: dict[str, Any] = {}
    created_at: datetime = datetime.utcnow()
    updated_at: datetime = datetime.utcnow()

    class Settings:
        name = "notifications"
        indexes = [[("world_id", 1), ("status", 1), ("team_id", 1)]]
