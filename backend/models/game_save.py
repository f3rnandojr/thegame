from beanie import Document, Indexed
from pydantic import Field
from datetime import datetime
from typing import Optional


class GameSave(Document):
    world_id: Indexed(str) = "legacy"
    save_name: str
    created_at: datetime = datetime.utcnow()
    updated_at: datetime = datetime.utcnow()

    league_id: Optional[str] = None
    season: str = "2026"
    current_round: int = 1

    user_team_id: Optional[str] = None
    user_team_name: Optional[str] = None

    # finance_currency: moeda em que os dados deste mundo estao de fato
    # gravados (nunca muda depois de criado). display_currency: so exibicao,
    # o jogador pode trocar a qualquer momento.
    finance_currency: str = "EUR"
    display_currency: str = "BRL"

    balance: int = 0
    results: list[dict] = []
    manager_coach_id: Optional[str] = None
    manager_team_id: Optional[str] = None
    manager_reputation: int = Field(default=50, ge=0, le=100)
    manager_employed: bool = False
    manager_goal: str = "avoid_relegation"
    manager_board_confidence: int = Field(default=60, ge=0, le=100)
    manager_fan_confidence: int = Field(default=60, ge=0, le=100)
    manager_offers: list[dict] = []
    manager_history: list[dict] = []

    class Settings:
        name = "game_saves"
