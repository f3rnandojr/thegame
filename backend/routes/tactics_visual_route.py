import re
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from models.player import Position
from models.tactics_visual_config import PositionSlot, TacticsVisualConfig, default_position_slots

router = APIRouter()

VALID_POSITIONS = {p.value for p in Position}
VALID_FIELD_COLORS = {"black", "green", "navy", "custom"}
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _defaults_payload():
    return dict(
        field_image_data_url=None,
        jersey_size=28,
        name_font_size=11,
        heart_size=10,
        bench_card_height=32,
        bench_columns=4,
        position_slots=[s.model_dump() for s in default_position_slots()],
        field_color="black",
        field_color_custom="#0b0b0f",
        field_stripes=True,
    )


# ~2 MB de imagem em base64 (data URL) fica uns 37% maior em texto.
MAX_IMAGE_DATA_URL_CHARS = int(2 * 1024 * 1024 * 1.37) + 200


class TacticsVisualPayload(BaseModel):
    field_image_data_url: Optional[str] = None
    jersey_size: int = 28
    name_font_size: int = 11
    heart_size: int = 10
    bench_card_height: int = 32
    bench_columns: int = 4
    position_slots: List[PositionSlot] = []
    field_color: str = "black"
    field_color_custom: str = "#0b0b0f"
    field_stripes: bool = True


def _validate(payload: TacticsVisualPayload):
    if payload.field_image_data_url and len(payload.field_image_data_url) > MAX_IMAGE_DATA_URL_CHARS:
        raise HTTPException(400, "Imagem excede 2 MB")
    if not (8 <= payload.jersey_size <= 48):
        raise HTTPException(400, "Tamanho da camisa fora do intervalo permitido (8-48)")
    if not (8 <= payload.name_font_size <= 18):
        raise HTTPException(400, "Tamanho do nome fora do intervalo permitido (8-18)")
    if not (6 <= payload.heart_size <= 18):
        raise HTTPException(400, "Tamanho da stamina fora do intervalo permitido (6-18)")
    if not (24 <= payload.bench_card_height <= 48):
        raise HTTPException(400, "Altura dos cartoes do banco fora do intervalo permitido (24-48)")
    if not (3 <= payload.bench_columns <= 6):
        raise HTTPException(400, "Colunas do banco fora do intervalo permitido (3-6)")
    if payload.position_slots:
        if len(payload.position_slots) != 22:
            raise HTTPException(400, "Sao esperadas 22 areas de posicao")
        for slot in payload.position_slots:
            if slot.position not in VALID_POSITIONS:
                raise HTTPException(400, f"Posicao invalida: {slot.position}")
            if not (0 <= slot.x <= 100 and 0 <= slot.y <= 100):
                raise HTTPException(400, "Coordenada de area fora do intervalo 0-100")
        gk_count = sum(1 for slot in payload.position_slots if slot.position == "GK")
        if gk_count != 1:
            raise HTTPException(400, "Deve haver exatamente 1 area de goleiro")
    if payload.field_color not in VALID_FIELD_COLORS:
        raise HTTPException(400, "Cor de campo invalida")
    if not HEX_COLOR_RE.match(payload.field_color_custom or ""):
        raise HTTPException(400, "Cor personalizada invalida (use #rrggbb)")


@router.get("")
async def get_tactics_visual_config():
    doc = await TacticsVisualConfig.find_one(TacticsVisualConfig.key == "global")
    if not doc:
        return _defaults_payload()
    data = doc.model_dump(exclude={"id", "key", "updated_at"})
    if not data.get("position_slots"):
        data["position_slots"] = [s.model_dump() for s in default_position_slots()]
    return data


@router.put("")
async def save_tactics_visual_config(payload: TacticsVisualPayload):
    _validate(payload)
    doc = await TacticsVisualConfig.find_one(TacticsVisualConfig.key == "global")
    if not doc:
        doc = TacticsVisualConfig(key="global")
    for field, value in payload.model_dump().items():
        setattr(doc, field, value)
    doc.updated_at = datetime.utcnow()
    if doc.id:
        await doc.replace()
    else:
        await doc.insert()
    return doc.model_dump(exclude={"id", "key", "updated_at"})


@router.post("/reset")
async def reset_tactics_visual_config():
    doc = await TacticsVisualConfig.find_one(TacticsVisualConfig.key == "global")
    if doc:
        await doc.delete()
    return _defaults_payload()
