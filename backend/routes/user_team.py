from fastapi import APIRouter, Query
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from models.user_team import UserTeam
from models.team import Team
from services.world_scope import get_in_world

router = APIRouter(prefix="/user-team", tags=["user_team"])


class SelectTeamBody(BaseModel):
    team_id: str
    world_id: str = "legacy"
    selected_strategy: Optional[str] = None
    selected_formation: Optional[str] = None
    attacking_focus: Optional[str] = "mixed"
    marking_style: Optional[str] = "normal"


@router.post("/select")
async def select_user_team(body: SelectTeamBody):
    if body.selected_formation:
        team = await get_in_world(Team, body.team_id, body.world_id)
        if team:
            team.current_formation = body.selected_formation
            await team.replace()

    existing = await UserTeam.find_one(UserTeam.world_id == body.world_id)
    if existing:
        existing.team_id = body.team_id
        existing.selected_strategy = body.selected_strategy
        existing.selected_formation = body.selected_formation
        existing.attacking_focus = body.attacking_focus or "mixed"
        existing.marking_style = body.marking_style or "normal"
        existing.updated_at = datetime.utcnow()
        existing.world_id = body.world_id
        await existing.save()
        return existing
    doc = UserTeam(
        team_id=body.team_id,
        world_id=body.world_id,
        selected_strategy=body.selected_strategy,
        selected_formation=body.selected_formation,
        attacking_focus=body.attacking_focus or "mixed",
        marking_style=body.marking_style or "normal",
    )
    await doc.insert()
    return doc


@router.get("")
async def get_user_team(world_id: str = Query("legacy")):
    return await UserTeam.find_one(UserTeam.world_id == world_id)
