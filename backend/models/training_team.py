from datetime import datetime
from beanie import Document, Indexed


class TrainingTeam(Document):
    world_id: Indexed(str) = "legacy"
    team_id: str
    season: int
    round: int
    executed_at: datetime = datetime.utcnow()
    results: list[dict] = []

    class Settings:
        name = "training_team"
