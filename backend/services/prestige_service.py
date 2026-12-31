"""Calcula o prestige de cada clube a partir do proprio elenco (media de
overall dos melhores jogadores), escalado relativamente aos outros clubes do
MESMO world_id, com ajuste manual por tradicao (scripts/prestige_overrides.json).

Usado tanto pela criacao de save (clonagem do baseline / mundo ao vivo) quanto
pela importacao de clubes europeus, logo depois que os times/jogadores existem
no world_id — e pelo scripts/calculate_prestige.py (CLI manual / baseline).
"""

from __future__ import annotations

import json
from pathlib import Path

from models.player import Player
from models.team import Team

TOP_N_PLAYERS = 14
PRESTIGE_MIN = 45
PRESTIGE_MAX = 95

OVERRIDES_PATH = Path(__file__).resolve().parents[1] / "scripts" / "prestige_overrides.json"


def load_prestige_overrides() -> dict[str, int]:
    if not OVERRIDES_PATH.is_file():
        return {}
    with OVERRIDES_PATH.open(encoding="utf-8") as handle:
        data = json.load(handle)
    return {name: int(value) for name, value in data.items() if not name.startswith("_")}


def scale_prestige(average: float, min_avg: float, max_avg: float) -> int:
    if max_avg <= min_avg:
        return round((PRESTIGE_MIN + PRESTIGE_MAX) / 2)
    ratio = (average - min_avg) / (max_avg - min_avg)
    return round(PRESTIGE_MIN + ratio * (PRESTIGE_MAX - PRESTIGE_MIN))


async def recalculate_world_prestige(world_id: str) -> list[dict]:
    """Recalcula e grava o prestige de todo clube do world_id dado. Retorna uma
    linha por clube (nome, media, prestige calculado/final, se usou override)."""
    teams = await Team.find(Team.world_id == world_id).to_list()
    if not teams:
        return []

    overrides = load_prestige_overrides()
    club_avg: dict[str, float] = {}
    rows: list[dict] = []
    no_players: list[str] = []

    for team in teams:
        players = await Player.find(Player.team_id == str(team.id), Player.world_id == world_id).to_list()
        if not players:
            no_players.append(team.name)
            continue
        overalls = sorted((float(p.overall or 0) for p in players), reverse=True)
        top = overalls[:TOP_N_PLAYERS]
        club_avg[str(team.id)] = sum(top) / len(top)

    if not club_avg:
        return []

    min_avg, max_avg = min(club_avg.values()), max(club_avg.values())

    for team in teams:
        tid = str(team.id)
        if tid not in club_avg:
            continue
        average = club_avg[tid]
        calculated = scale_prestige(average, min_avg, max_avg)
        override = overrides.get(team.name)
        new_prestige = override if override is not None else calculated
        team.prestige = new_prestige
        # Escrita via colecao crua: baseline e somente-leitura para Team.replace()
        # (models/world_document.py), e este recalculo precisa valer tambem ali.
        await Team.get_pymongo_collection().update_one(
            {"_id": team.id}, {"$set": {"prestige": new_prestige}},
        )
        rows.append({
            "team_id": tid, "name": team.name, "country": team.country,
            "average": average, "calculated_prestige": calculated,
            "new_prestige": new_prestige, "override": override is not None,
        })

    rows.sort(key=lambda r: -r["new_prestige"])
    return rows
