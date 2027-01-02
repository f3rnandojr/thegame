from beanie import Document, Indexed
from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class ScoutPreset(Document):
    world_id: Indexed(str) = "legacy"
    name: str
    filters: dict = {}
    created_at: datetime = datetime.utcnow()

    class Settings:
        name = "scout_presets"


class ScoutWatchlistEntry(Document):
    world_id: Indexed(str) = "legacy"
    player_id: Indexed(str)
    created_at: datetime = datetime.utcnow()

    class Settings:
        name = "scout_watchlist"
