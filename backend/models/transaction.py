from beanie import Document, Indexed
from datetime import datetime
from typing import Optional


class Transaction(Document):
    world_id:      Indexed(str) = "legacy"
    team_id:        str
    team_name:      str
    type:           str
    category:       str
    description:    str
    amount:         int
    date:           datetime
    reference_id:   Optional[str] = None
    reference_type: Optional[str] = None

    class Settings:
        name = "transactions"
