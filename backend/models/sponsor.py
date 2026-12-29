from beanie import Document, Indexed
from typing import Optional


class Sponsor(Document):
    world_id:        Indexed(str) = "legacy"
    name:             str
    category:         str
    country:          str
    nationality_code: str = ""
    budget_total:     int
    budget_used:      int = 0
    prestige:         int
    logo_url:         str = ""
    active:           bool = True

    class Settings:
        name = "sponsors"
