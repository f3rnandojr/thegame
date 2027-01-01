from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from models.tactics_visual_config import TacticsVisualConfig

router = APIRouter()

DEFAULTS = dict(
    field_image_data_url=None,
    jersey_size=28,
    name_font_size=11,
    heart_size=10,
    bench_card_height=32,
    bench_columns=4,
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


@router.get("")
async def get_tactics_visual_config():
    doc = await TacticsVisualConfig.find_one(TacticsVisualConfig.key == "global")
    if not doc:
        return DEFAULTS
    return doc.model_dump(exclude={"id", "key", "updated_at"})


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
    return DEFAULTS
