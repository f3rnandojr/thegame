from datetime import datetime
from beanie import Document, Indexed


class GameState(Document):
    world_id: Indexed(str) = "legacy"
    user_id: str = "default"
    current_season: int = 2026
    current_day: int = 1
    current_phase: str = "preseason"
    preseason_days: int = 10
    last_finance_month: str = ""
    last_loan_reeval_month: str = ""
    last_growth_month: str = ""
    created_at: datetime = datetime.utcnow()
    updated_at: datetime = datetime.utcnow()

    class Settings:
        name = "game_states"
