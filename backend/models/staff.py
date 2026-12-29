from beanie import Document, Indexed
from pydantic import Field


class Staff(Document):
    world_id: Indexed(str) = "legacy"
    team_id: str
    role: str = "scout"
    judgement: int = Field(default=55, ge=0, le=100)
    negotiation: int = Field(default=55, ge=0, le=100)

    class Settings:
        name = "staff"
