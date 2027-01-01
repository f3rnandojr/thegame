from datetime import datetime
from typing import List, Optional
from beanie import Document
from pydantic import BaseModel


class PositionSlot(BaseModel):
    id: str
    label: str
    position: str
    x: float
    y: float


def _row(y, items):
    return [PositionSlot(id=f"{y}-{i}", label=label, position=position, x=x, y=y)
            for i, (label, position, x) in enumerate(items)]


def default_position_slots() -> List[PositionSlot]:
    slots = []
    slots += _row(10, [("LW", "LW", 10), ("ST", "ST", 30), ("ST", "ST", 50), ("ST", "ST", 70), ("RW", "RW", 90)])
    slots += _row(28, [("CAM", "CAM", 30), ("CAM", "CAM", 50), ("CAM", "CAM", 70)])
    slots += _row(46, [("LM", "CM", 10), ("CM", "CM", 30), ("CM", "CM", 50), ("CM", "CM", 70), ("RM", "CM", 90)])
    slots += _row(62, [("CDM", "CDM", 30), ("CDM", "CDM", 50), ("CDM", "CDM", 70)])
    slots += _row(78, [("LB", "LB", 10), ("CB", "CB", 30), ("CB", "CB", 50), ("CB", "CB", 70), ("RB", "RB", 90)])
    slots += _row(92, [("GK", "GK", 50)])
    return slots


class TacticsVisualConfig(Document):
    """Configuracao visual global da tela de tatica (campo/camisa/nome/stamina/
    banco/areas de posicao) -- vale para todos os saves, fora dos dados do mundo."""
    key: str = "global"
    field_image_data_url: Optional[str] = None
    jersey_size: int = 28
    name_font_size: int = 11
    heart_size: int = 10
    bench_card_height: int = 32
    bench_columns: int = 4
    position_slots: List[PositionSlot] = []
    # Cor do gramado/banco: "black" (padrao), "green", "navy" ou "custom"
    # (usa field_color_custom). Imagem importada tem prioridade sobre a cor.
    field_color: str = "black"
    field_color_custom: str = "#0b0b0f"
    field_stripes: bool = True
    updated_at: datetime = datetime.utcnow()

    class Settings:
        name = "tactics_visual_config"
