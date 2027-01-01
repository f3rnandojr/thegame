from beanie import Indexed
from models.world_document import WorldDocument
from typing import Optional
from pydantic import BaseModel, Field
from models.club_finances import ClubFinances


class TransferPriority(BaseModel):
    type: str
    min_age: int = 0
    min_ovr: int = 0
    weight: float = 1.0


class TransferProfile(BaseModel):
    philosophy: str = "balanced"
    preferred_market: list[str] = Field(default_factory=lambda: ["domestic", "latam"])
    priorities: list[TransferPriority] = Field(default_factory=list)


class Team(WorldDocument):
    world_id:    Indexed(str) = "legacy"
    name:        str
    coach_id:    Optional[str] = None
    starter_ids: list[str] = []
    bench_ids:   list[str] = []
    country:     Optional[str] = None
    division:    Optional[int] = None
    logo_url:    str = ""
    finances:    ClubFinances = ClubFinances()
    prestige:    int = 50
    stadium_id:  Optional[str] = None
    coach_salary: float = 0
    is_in_debt: bool = False
    current_formation: str = "4-3-3"
    # Posicao tatica por jogador (player_id -> Position.value), distinta da
    # posicao natural do jogador (Player.position). Nunca grava em Player;
    # a simulacao usa esse override so em memoria (engine/simulation.py).
    tactical_positions: dict[str, str] = Field(default_factory=dict)
    transfer_profile: TransferProfile = Field(default_factory=TransferProfile)
    season_goal: str = "avoid_relegation"
    board_confidence: int = Field(default=60, ge=0, le=100)
    fan_confidence: int = Field(default=60, ge=0, le=100)
    ultimatum_games_left: Optional[int] = None
    coach_grace_games_left: int = 3
    coach_tenure_games: int = 0
    coach_tenure_wins: int = 0
    consecutive_losses: int = 0
    loss_streak_alerted: bool = False
    external_id: Optional[str] = None
    source: Optional[str] = None
    # "" (nenhuma), "champions", "europa" ou "conference" -- define a janela de
    # dias da rodada (services/match_schedule_service.py). Vazio por enquanto.
    european_competition: str = ""

    class Settings:
        name = "teams"
        indexes = ["world_id", [("source", 1), ("external_id", 1), ("world_id", 1)]]
