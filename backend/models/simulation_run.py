from datetime import datetime
from typing import Optional

from beanie import Document, Indexed
from pydantic import Field


class SimulationRun(Document):
    # Lab reports are operational records, not documents in a game world.
    # Keep legacy rows (historically tagged baseline) readable in the routes.
    world_id: Indexed(str) = "lab"
    mode: str = "simulation"
    label: Optional[str] = None
    seed: int
    seasons_requested: int
    seasons_completed: int = 0
    status: str = "queued"
    cancel_requested: bool = False
    progress: dict = Field(default_factory=lambda: {
        "percent": 0.0,
        "completed_matches": 0,
        "total_matches": 0,
        "current_season": 0,
        "current_division": None,
        "current_round": 0,
    })
    summary: Optional[dict] = None
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    class Settings:
        name = "simulation_runs"
