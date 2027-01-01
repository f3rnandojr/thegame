from datetime import datetime
from typing import Optional
from beanie import Document


class TacticsVisualConfig(Document):
    """Configuracao visual global da tela de tatica (campo/camisa/nome/stamina/
    banco) -- vale para todos os saves, fora dos dados do mundo."""
    key: str = "global"
    field_image_data_url: Optional[str] = None
    jersey_size: int = 28
    name_font_size: int = 11
    heart_size: int = 10
    bench_card_height: int = 32
    bench_columns: int = 4
    updated_at: datetime = datetime.utcnow()

    class Settings:
        name = "tactics_visual_config"
