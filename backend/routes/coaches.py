from fastapi import APIRouter, HTTPException, Query
from typing import Optional
from models.coach import Coach
from services.world_scope import get_in_world

router = APIRouter(prefix="/coaches", tags=["coaches"])

@router.get("/")
async def list_coaches(world_id: str = Query("legacy"), available: Optional[bool] = Query(None)):
    coaches = await Coach.find(Coach.world_id == world_id).to_list()
    if available is not None:
        coaches = [c for c in coaches if c.available == available]
    coaches.sort(key=lambda c: -int(c.reputation or 0))
    return [{"_id": str(c.id), "name": c.name, "nationality": c.nationality,
             "play_style": c.play_style, "preferred_formation": c.preferred_formation,
             "reputation": c.reputation, "available": c.available,
             "attacking_focus": getattr(c, "attacking_focus", None) or "mixed",
             "attributes": c.attributes.dict()} for c in coaches]

@router.get("/{coach_id}")
async def get_coach(coach_id: str, world_id: str = Query("legacy")):
    coach = await get_in_world(Coach, coach_id, world_id)
    if not coach:
        raise HTTPException(404, "Treinador não encontrado")
    return {"_id": str(coach.id), "name": coach.name, "nationality": coach.nationality,
            "play_style": coach.play_style, "preferred_formation": coach.preferred_formation,
            "reputation": coach.reputation,
            "attacking_focus": getattr(coach, "attacking_focus", None) or "mixed",
            "attributes": coach.attributes.dict()}
