from beanie import Document, Indexed
from pydantic import BaseModel
from typing import Optional
from datetime import datetime


LEVEL_CONFIG = {
    'basico':    {'monthly_cost': 20_000,  'ovr_min': 45, 'ovr_max': 55, 'max_potential': 65, 'scout_rating': 30, 'label': 'Básico'},
    'adequado':  {'monthly_cost': 50_000,  'ovr_min': 50, 'ovr_max': 60, 'max_potential': 72, 'scout_rating': 45, 'label': 'Adequado'},
    'bom':       {'monthly_cost': 120_000, 'ovr_min': 55, 'ovr_max': 65, 'max_potential': 78, 'scout_rating': 60, 'label': 'Bom'},
    'excelente': {'monthly_cost': 250_000, 'ovr_min': 58, 'ovr_max': 68, 'max_potential': 84, 'scout_rating': 75, 'label': 'Excelente'},
    'top':       {'monthly_cost': 500_000, 'ovr_min': 60, 'ovr_max': 72, 'max_potential': 92, 'scout_rating': 90, 'label': 'World-Class'},
}

LEVEL_ORDER = ['basico', 'adequado', 'bom', 'excelente', 'top']


class YouthAcademy(Document):
    world_id: Indexed(str) = "legacy"
    team_id: str
    level: str = 'basico'
    monthly_cost: int = 20_000
    scout_rating: int = 30
    last_intake_season: Optional[int] = None
    created_at: datetime = datetime.utcnow()

    class Settings:
        name = "youth_academies"
