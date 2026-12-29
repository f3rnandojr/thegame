from beanie import Document, Indexed
from datetime import datetime
from typing import Optional


class Sponsorship(Document):
    world_id:       Indexed(str) = "legacy"
    sponsor_id:       str
    sponsor_name:     str
    team_id:          str
    team_name:        str
    category:         str
    value_per_year:   int
    payment_schedule: str = "monthly"
    start_date:       datetime
    end_date:         datetime
    min_position:     Optional[int] = None
    min_division:     Optional[int] = None
    status:           str = "active"
    auto_renew:       bool = False
    renewal_value:    Optional[int] = None

    class Settings:
        name = "sponsorships"
