from beanie import Document, Indexed
from pydantic import BaseModel, ConfigDict, Field
from typing import Optional
from datetime import datetime


class CalculationLog(BaseModel):
    att_val:   float
    def_val:   float
    threshold: float
    roll:      float
    result:    str  # "success" | "failure"


class PlayerPosition(BaseModel):
    id:       str
    name:     str
    team:     str
    number:   int = 0
    position: str = ""
    x:        float
    y:        float
    has_ball: bool = False


class MatchEvent(BaseModel):
    minute:          int
    type:            str
    team:            str
    zone:            Optional[str] = None
    player_name:     Optional[str] = None
    target_player_name: Optional[str] = None
    related_player_name: Optional[str] = None
    detail:          Optional[str] = None
    x:               Optional[float] = None
    y:               Optional[float] = None
    target_x:        Optional[float] = None
    target_y:        Optional[float] = None
    event_index:     Optional[int] = None
    player_positions: list[PlayerPosition] = Field(default_factory=list)
    calculation_log: Optional[CalculationLog] = None


class MatchInstructions(BaseModel):
    user_lineup: Optional[dict[str, list[str]]] = None
    home_lineup: Optional[dict[str, list[str]]] = None
    away_lineup: Optional[dict[str, list[str]]] = None
    player_roles: dict[str, str] = Field(default_factory=dict)

    model_config = ConfigDict(extra="allow")


class MatchResult(BaseModel):
    home: int = 0
    away: int = 0


class MatchAnalysis(BaseModel):
    minute:            int
    type:              str
    urgency:           Optional[str] = None
    player_name:       Optional[str] = None
    message:           str
    suggestion:        Optional[str] = None
    suggestion_player: Optional[str] = None
    accepted:          Optional[bool] = None


class Match(Document):
    world_id:           Indexed(str) = "legacy"
    home_team_id:       str
    away_team_id:       str
    league_id:          Optional[str] = None
    league_name:        Optional[str] = None
    round_number:       Optional[int] = None
    score:              MatchResult = MatchResult()
    events:             list[MatchEvent] = []
    analysis:           list[MatchAnalysis] = []
    player_ratings:     dict = {}
    stamina_snapshots:  dict = {}
    match_instructions: MatchInstructions = Field(default_factory=MatchInstructions)
    pass_stats:         dict = {}
    attendance:         int = 0
    ticket_revenue:     int = 0
    played_at:          datetime = datetime.utcnow()

    class Settings:
        name = "matches"
