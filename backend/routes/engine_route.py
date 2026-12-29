from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from engine.growth_engine import process_monthly_growth
from models.player import Player
from services.world_scope import get_in_world


router = APIRouter(tags=["engine"])


class TrainingRequest(BaseModel):
    training_regimen: str


@router.post("/process-monthly-growth")
async def run_monthly_growth(world_id: str = Query("legacy")):
    results = await process_monthly_growth(world_id)
    return {
        "status": "SUCCESS",
        "players_processed": len(results),
        "results": results,
    }


@router.put("/player/{player_id}/training")
async def update_training(player_id: str, body: TrainingRequest, world_id: str = Query("legacy")):
    regimen = body.training_regimen.upper()
    if regimen not in ("LIGHT", "BALANCED", "HEAVY"):
        raise HTTPException(400, "Regime invalido")

    player = await get_in_world(Player, player_id, world_id)
    if not player:
        raise HTTPException(404, "Jogador nao encontrado")

    player.training_regimen = regimen
    await player.replace()
    return {"status": "ok", "player_id": player_id, "training_regimen": regimen}
