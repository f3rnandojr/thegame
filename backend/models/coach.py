from beanie import Indexed
from models.world_document import WorldDocument
from pydantic import BaseModel, Field
from enum import Enum
from typing import Optional


class PlayStyle(str, Enum):
    COUNTER_ATTACK = "counter_attack"
    POSSESSION     = "possession"
    DIRECT         = "direct"
    HIGH_PRESS     = "high_press"
    PARK_THE_BUS   = "park_the_bus"


class Formation(str, Enum):
    F_4_3_3   = "4-3-3"
    F_4_4_2   = "4-4-2"
    F_4_2_3_1 = "4-2-3-1"
    F_3_5_2   = "3-5-2"
    F_5_3_2   = "5-3-2"
    F_4_1_4_1 = "4-1-4-1"


class AttackingFocus(str, Enum):
    MIXED   = "mixed"
    CENTRAL = "central"
    WIDE    = "wide"
    LEFT    = "left"
    RIGHT   = "right"
    DIRECT  = "direct"


class CoachAttributes(BaseModel):
    pressing:       int = Field(default=50, ge=0, le=100)
    attacking_line: int = Field(default=50, ge=0, le=100)
    tempo:          int = Field(default=50, ge=0, le=100)
    width:          int = Field(default=50, ge=0, le=100)
    set_pieces:     int = Field(default=50, ge=0, le=100)


class CoachTitle(BaseModel):
    competition: str
    season:      str
    team_id:     str
    team_name:   str


class Coach(WorldDocument):
    world_id:            Indexed(str) = "legacy"
    name:                str
    nationality:         str
    nationality_code:    str = ""
    play_style:          PlayStyle
    preferred_formation: Formation
    attributes:          CoachAttributes = CoachAttributes()
    man_management:      int = Field(default=50, ge=0, le=100)
    marking_style:       str = "normal"
    game_management:     str = "balanced"
    attacking_focus:     AttackingFocus = AttackingFocus.MIXED
    reputation:          int = Field(default=50, ge=0, le=100)
    titles_won:          int = 0
    titles:              list[CoachTitle] = Field(default_factory=list)
    is_user_manager:     bool = False
    available:           bool = False
    unemployed_seasons:  int = 0

    class Settings:
        name = "coaches"
