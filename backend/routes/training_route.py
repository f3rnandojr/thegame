import random
from datetime import datetime
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from config import (
    MONTHS_PER_YEAR, DAILY_TRAINING_ROUNDS_PER_MONTH, TRAINING_HEAVY_MULT, TRAINING_LIGHT_MULT,
)
from engine.growth_engine import points_from_budget, apply_attribute_growth, yearly_growth_target
from models.player import Player
from models.team import Team
from models.training_team import TrainingTeam
from services.world_scope import get_in_world


router = APIRouter(tags=["training"])


class TrainingPayload(BaseModel):
    team_id: str
    world_id: str = "legacy"
    current_season: int = 2026
    current_round: int = 1
    regimens: dict[str, str] = {}


def normalize_regimen(value: str | None) -> str:
    regimen = (value or "BALANCED").upper()
    return regimen if regimen in ("LIGHT", "BALANCED", "HEAVY") else "BALANCED"


def performance_multiplier(player: Player) -> float:
    rating = float(getattr(player, "monthly_rating", 0.0) or 0.0)
    return 1.2 if rating >= 7.0 else 1.0


def round_growth_target(age: int) -> float:
    """Meta de ganho de overall por rodada, no regime BALANCED, derivada da
    meta anual compartilhada com o motor mensal (config.GROWTH_TARGET_PER_YEAR_*)."""
    return yearly_growth_target(age) / MONTHS_PER_YEAR / DAILY_TRAINING_ROUNDS_PER_MONTH


@router.post("/process")
async def process_team_training(payload: TrainingPayload):
    team = await get_in_world(Team, payload.team_id, payload.world_id)
    if not team:
        raise HTTPException(404, "Time nao encontrado")

    existing_log = await TrainingTeam.find_one(
        TrainingTeam.team_id == payload.team_id,
        TrainingTeam.season == payload.current_season,
        TrainingTeam.round == payload.current_round,
        TrainingTeam.world_id == payload.world_id,
    )
    if existing_log:
        raise HTTPException(409, "Treino ja realizado nesta rodada")

    roster_ids = list(dict.fromkeys([*(team.starter_ids or []), *(team.bench_ids or [])]))
    players = []
    for player_id in roster_ids:
        player = await get_in_world(Player, player_id, payload.world_id)
        if player:
            players.append(player)

    compiled_results = []

    for player in players:
        regimen = normalize_regimen(payload.regimens.get(str(player.id), player.training_regimen))
        ovr_before = float(player.overall or 0)
        stamina_before = int(player.stamina or 0)
        injury_duration = 0
        status = "MAINTAINED"

        if player.is_injured:
            player.stamina = min(100, stamina_before + 20)
            player.injury_rounds_left = max(0, int(player.injury_rounds_left or 0) - 1)
            if player.injury_rounds_left == 0:
                player.is_injured = False
                player.current_injury = None
            await player.replace()
            compiled_results.append({
                "player_id": str(player.id),
                "player_name": player.name,
                "regimen": "REHAB",
                "stamina_before": stamina_before,
                "stamina_after": player.stamina,
                "ovr_before": ovr_before,
                "ovr_after": float(player.overall or 0),
                "status": "REHAB",
                "injury_duration": player.injury_rounds_left,
            })
            continue

        injury_chance = 0
        if regimen == "BALANCED" and stamina_before < 40:
            injury_chance = 10
        elif regimen == "HEAVY":
            injury_chance = 5
            if stamina_before < 60:
                injury_chance += 15
            if player.age > 30:
                injury_chance += 20
            injury_chance += max(0, int(player.injury_proneness or 5) - 10)

        if random.randint(1, 100) <= injury_chance:
            player.is_injured = True
            player.injuries_this_season = int(player.injuries_this_season or 0) + 1
            injury_duration = random.randint(2, 5) if player.age > 30 else random.randint(1, 3)
            player.injury_rounds_left = injury_duration
            player.stamina = max(10, stamina_before - 20)
            status = "INJURED"
            growth_budget = 0.0
        else:
            multiplier = performance_multiplier(player)
            base_round_target = round_growth_target(player.age)
            jitter = random.uniform(0.7, 1.3)
            if regimen == "LIGHT":
                stamina_gain = random.randint(15, 25)
                growth_budget = base_round_target * TRAINING_LIGHT_MULT * jitter * multiplier
            elif regimen == "HEAVY":
                stamina_gain = random.randint(-10, -3)
                growth_budget = base_round_target * TRAINING_HEAVY_MULT * jitter * multiplier
            else:
                stamina_gain = random.randint(5, 12)
                growth_budget = base_round_target * jitter * multiplier

            player.stamina = max(0, min(100, stamina_before + stamina_gain))

        potential = int(player.potential or 0) or 99
        growth_points = points_from_budget(growth_budget)
        evolved = apply_attribute_growth(player, growth_points)
        status = "EVOLVED" if evolved else ("INJURED" if status == "INJURED" else "MAINTAINED")
        # Reescala o valor atual (que pode ter vindo de importacao em euro)
        # na mesma proporcao da mudanca de overall, em vez de recalcular do
        # zero com calc_market_value - isso sobrescrevia valores importados.
        if evolved and ovr_before > 0 and player.overall != ovr_before:
            ratio = max(0.5, min(2.0, player.overall / ovr_before))
            player.market_value = max(1, round((player.market_value or 0) * ratio))
        player.training_regimen = regimen
        await player.replace()

        compiled_results.append({
            "player_id": str(player.id),
            "player_name": player.name,
            "regimen": regimen,
            "stamina_before": stamina_before,
            "stamina_after": player.stamina,
            "ovr_before": ovr_before,
            "ovr_after": player.overall,
            "status": status,
            "injury_duration": injury_duration,
        })

    log = TrainingTeam(
        team_id=payload.team_id,
        season=payload.current_season,
        round=payload.current_round,
        executed_at=datetime.utcnow(),
        results=compiled_results,
        world_id=payload.world_id,
    )
    await log.insert()

    return {"status": "SUCCESS", "results": compiled_results, "training_id": str(log.id)}


@router.get("/status")
async def training_status(team_id: str, current_season: int = 2026, current_round: int = 1, world_id: str = "legacy"):
    existing_log = await TrainingTeam.find_one(
        TrainingTeam.team_id == team_id,
        TrainingTeam.season == current_season,
        TrainingTeam.round == current_round,
        TrainingTeam.world_id == world_id,
    )
    return {
        "available": existing_log is None,
        "already_trained": existing_log is not None,
        "training_id": str(existing_log.id) if existing_log else None,
        "current_round": current_round,
        "season": current_season,
    }
