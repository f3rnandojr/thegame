from datetime import datetime
from typing import Any, Optional

from beanie import Document, Indexed
from pydantic import Field


class TransferProposal(Document):
    world_id: Indexed(str) = "legacy"
    player_id: str
    from_team_id: Optional[str] = None
    to_team_id: Optional[str] = None
    offer_type: str
    status: str = "pending"
    offer_details: dict[str, Any] = Field(default_factory=dict)
    created_at_day: int
    resolves_at_day: int
    created_at: datetime = datetime.utcnow()
    updated_at: datetime = datetime.utcnow()

    class Settings:
        name = "transfer_proposals"
