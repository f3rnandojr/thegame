from beanie import Indexed
from models.world_document import WorldDocument
from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum
from datetime import datetime


class Position(str, Enum):
    GK  = "GK"
    CB  = "CB"
    LB  = "LB"
    RB  = "RB"
    CDM = "CDM"
    CM  = "CM"
    CAM = "CAM"
    LW  = "LW"
    RW  = "RW"
    ST  = "ST"


class TacticalRole(str, Enum):
    # Goleiros
    TRADITIONAL           = "traditional"
    TRADITIONAL_KEEPER    = "traditional_keeper"
    SWEEPER_KEEPER        = "sweeper_keeper"
    DISTRIBUTOR           = "distributor"
    # Zagueiros
    STOPPER               = "stopper"
    LIBERO                = "libero"
    BALL_PLAYING          = "ball_playing"
    NO_NONSENSE           = "no_nonsense"
    # Laterais
    FULL_BACK             = "full_back"
    WING_BACK             = "wing_back"
    ATTACKING_FULLBACK    = "attacking_fullback"
    DEFENSIVE_FULLBACK    = "defensive_fullback"
    INVERTED_FULLBACK     = "inverted_fullback"
    # Meio-campistas
    ANCHOR               = "anchor"
    DEFENSIVE            = "defensive"
    BALL_WINNER          = "ball_winner"
    DEEP_LYING_PLAYMAKER = "deep_lying_playmaker"
    BOX_TO_BOX           = "box_to_box"
    RITMISTA             = "ritmista"
    ADVANCED_PLAYMAKER   = "advanced_playmaker"
    ARMADOR_OFENSIVO     = "armador_ofensivo"
    SHADOW_STRIKER       = "shadow_striker"
    # Atacantes
    ADVANCED_FORWARD      = "advanced_forward"
    POACHER               = "poacher"
    INSIDE_FORWARD        = "inside_forward"
    WINGER                = "winger"
    TARGET_MAN            = "target_man"
    FALSE_NINE            = "false_nine"
    WIDE_FORWARD          = "wide_forward"


class PlayerAttributes(BaseModel):
    pace:         int = Field(default=50, ge=1, le=99)
    passing:      int = Field(default=50, ge=1, le=99)
    dribbling:    int = Field(default=50, ge=1, le=99)
    shooting:     int = Field(default=50, ge=1, le=99)
    defending:    int = Field(default=50, ge=1, le=99)
    tackling:     int = Field(default=50, ge=1, le=99)
    aerial:       int = Field(default=50, ge=1, le=99)
    physical:     int = Field(default=50, ge=1, le=99)
    stamina:      int = Field(default=50, ge=1, le=99)
    composure:    int = Field(default=50, ge=1, le=99)
    positioning:  int = Field(default=50, ge=1, le=99)
    reflexes:     Optional[int] = None
    handling:     Optional[int] = None
    distribution: Optional[int] = None


class PlayerStatus(str, Enum):
    CONTRATADO = "contratado"
    EMPRESTADO = "emprestado"
    LIVRE      = "livre"
    LESIONADO  = "lesionado"


class InjuryStatus(BaseModel):
    type:           str
    severity:       str
    recovery_weeks: int
    available_from: str


class Player(WorldDocument):
    world_id:          Indexed(str) = "legacy"
    name:              str
    age:               int
    nationality:       str
    nationality_code:  str = ""
    position:          Position
    jersey_number:     int = 0
    tactical_role:     Optional[TacticalRole] = None
    team_id:           Optional[str] = None
    attributes:        PlayerAttributes = PlayerAttributes()
    injury_proneness:  int = Field(default=5, ge=1, le=20)
    recovery_time:     float = Field(default=1.0)
    is_captain:        bool = False
    moral:             float = Field(default=6.5, ge=1.0, le=10.0)
    aerial_threat:     str = "normal"
    overall:           float = 0
    market_value:      int = 0
    market_value_previous: int = 0
    contract_end:      Optional[datetime] = None
    status:            PlayerStatus = PlayerStatus.CONTRATADO
    owner_team_id:     Optional[str] = None
    loan_end:          Optional[datetime] = None
    salary:            int = 0
    signing_bonus_total: int = 0
    signing_bonus_monthly: int = 0
    signing_bonus_months: int = 0
    potential:         int = 0
    growth_rate:       float = 1.0
    training_regimen:  str = "BALANCED"
    stamina:           int = 100
    monthly_matches:   int = 0
    monthly_rating:    float = 0.0
    is_injured:        bool = False
    injury_rounds_left: int = 0
    current_injury:    Optional[InjuryStatus] = None
    injuries_this_season: int = 0
    is_retired:        bool = False
    retired_at_season: Optional[int] = None
    yellow_cards_season: int = 0
    suspended_until_round: int = 0
    suspension_reason: str = ""
    listed_for_loan: bool = False
    loan_listed_manual: bool = False
    joined_team_at:    Optional[datetime] = None
    listed_for_transfer: bool = False
    transfer_listed_manual: bool = False
    low_moral_streak: int = 0
    market_status: Optional[str] = None

    class Settings:
        name = "players"
