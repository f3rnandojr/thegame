from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from models.team  import Team
from models.match import Match, MatchResult
from engine.simulation import simulate_match

router = APIRouter(prefix="/match", tags=["match"])

class SimulateRequest(BaseModel):
    home_team_id: str
    away_team_id: str

@router.post("/simulate")
async def simulate(req: SimulateRequest):
    home = await Team.get(req.home_team_id)
    away = await Team.get(req.away_team_id)

    if not home:
        raise HTTPException(404, f"Time casa não encontrado: {req.home_team_id}")
    if not away:
        raise HTTPException(404, f"Time visitante não encontrado: {req.away_team_id}")

    events, score = await simulate_match(home, away)

    match = Match(
        home_team_id=req.home_team_id,
        away_team_id=req.away_team_id,
        score=MatchResult(home=score["home"], away=score["away"]),
        events=events
    )
    await match.insert()

    return {
        "match_id": str(match.id),
        "score":    score,
        "events":   [e.dict() for e in events]
    }

@router.get("/{match_id}/events")
async def get_events(match_id: str):
    match = await Match.get(match_id)
    if not match:
        raise HTTPException(404, "Partida não encontrada")
    return {"match_id": match_id, "score": match.score.dict(), "events": [e.dict() for e in match.events]}
