from fastapi import APIRouter, HTTPException
from models.opponent_state import OpponentState

router = APIRouter(prefix="/opponent-state", tags=["opponent-state"])


@router.get("/latest")
async def get_latest():
    col = OpponentState.get_motor_collection()
    doc = await col.find_one(sort=[("updated_at", -1)])
    if not doc:
        raise HTTPException(404, "Nenhum estado de adversário encontrado")
    doc["_id"] = str(doc["_id"])
    return doc


@router.get("/{match_id}")
async def get_by_match(match_id: str):
    state = await OpponentState.find_one(OpponentState.match_id == match_id)
    if not state:
        raise HTTPException(404, f"Estado não encontrado para match_id: {match_id}")
    return state.dict()
