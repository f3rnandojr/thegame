from datetime import datetime
from beanie import Document, Indexed


class GameState(Document):
    world_id: Indexed(str) = "legacy"
    user_id: str = "default"
    current_season: int = 2026
    current_day: int = 1
    current_phase: str = "preseason"
    preseason_days: int = 10
    # Ancora da temporada (mes/dia em que a pre-temporada termina e a
    # temporada comeca). Default 1/abr preserva o comportamento de todo save
    # ja existente; saves novos de clube europeu usam 1/ago (ver select_save_team).
    season_start_month: int = 4
    season_start_day: int = 1
    last_finance_month: str = ""
    last_loan_reeval_month: str = ""
    last_growth_month: str = ""
    last_transfer_window_reset: str = ""
    last_transfer_list_reeval_month: str = ""
    created_at: datetime = datetime.utcnow()
    updated_at: datetime = datetime.utcnow()

    class Settings:
        name = "game_states"

    def season_anchor(self, year: int | None = None) -> datetime:
        """Data em que a pre-temporada termina e a temporada comeca."""
        return datetime(year if year is not None else self.current_season, self.season_start_month, self.season_start_day)
