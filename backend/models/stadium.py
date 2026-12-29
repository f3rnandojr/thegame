from beanie import Indexed
from models.world_document import WorldDocument
from pydantic import BaseModel
from typing import Optional


class SectionPrices(BaseModel):
    capacity:        int
    suggested_price: int
    current_price:   int


class StadiumSections(BaseModel):
    arquibancada: SectionPrices
    cadeira:      SectionPrices
    camarote:     SectionPrices


class Stadium(WorldDocument):
    world_id:        Indexed(str) = "legacy"
    name:            str
    nickname:        str = ""
    team_id:         str
    league_id:       Optional[str] = None
    city:            str
    state:           str
    country:         str = "Brasil"
    capacity:        int
    sections:        StadiumSections
    has_vip:         bool = False
    has_skybox:      bool = False
    renovation_year: Optional[int] = None

    class Settings:
        name = "stadiums"
