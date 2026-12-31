"""Recalcula o prestige dos clubes a partir do elenco real (media de overall dos
melhores jogadores), em vez do valor fixo (quase sempre 50, ver models/team.py).

Nao mexe em nenhuma regra de transferencia, treinador ou financas: so le
Player/Team e, com --apply, grava o campo Team.prestige.

Uso:
    python scripts/calculate_prestige.py                 (so mostra a tabela)
    python scripts/calculate_prestige.py --apply         (grava baseline + saves)
    python scripts/calculate_prestige.py --world-id <id> (restringe a 1 world_id)
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

# --- Constantes -------------------------------------------------------------
TOP_N_PLAYERS = 18
PRESTIGE_MIN = 35
PRESTIGE_MAX = 95


async def _load_db():
    load_dotenv()
    client = AsyncIOMotorClient(os.getenv("MONGO_URI"))
    return client[os.getenv("MONGO_DB", "fmengine")]


async def _world_ids(db, only_world_id: str | None) -> list[str]:
    if only_world_id:
        return [only_world_id]
    return sorted(await db.teams.distinct("world_id"))


async def _club_average(db, world_id: str, team_id: str) -> float | None:
    players = await db.players.find(
        {"world_id": world_id, "team_id": team_id},
        {"overall": 1},
    ).to_list(length=None)
    if not players:
        return None
    overalls = sorted((float(p.get("overall") or 0) for p in players), reverse=True)
    top = overalls[:TOP_N_PLAYERS]
    return sum(top) / len(top)


def _scale_prestige(average: float, min_avg: float, max_avg: float) -> int:
    if max_avg <= min_avg:
        return round((PRESTIGE_MIN + PRESTIGE_MAX) / 2)
    ratio = (average - min_avg) / (max_avg - min_avg)
    return round(PRESTIGE_MIN + ratio * (PRESTIGE_MAX - PRESTIGE_MIN))


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Grava o prestige calculado (sem isso, so mostra a tabela).")
    parser.add_argument("--world-id", default=None, help="Restringe o calculo/gravacao a um unico world_id.")
    args = parser.parse_args()

    db = await _load_db()
    world_ids = await _world_ids(db, args.world_id)

    no_players_warnings: list[tuple[str, str]] = []
    all_rows: list[dict] = []

    for world_id in world_ids:
        teams = await db.teams.find({"world_id": world_id}).to_list(length=None)
        if not teams:
            continue

        club_avg: dict[str, float] = {}
        for team in teams:
            avg = await _club_average(db, world_id, str(team["_id"]))
            if avg is None:
                no_players_warnings.append((world_id, team.get("name", str(team["_id"]))))
                continue
            club_avg[str(team["_id"])] = avg

        if not club_avg:
            continue

        min_avg = min(club_avg.values())
        max_avg = max(club_avg.values())

        for team in teams:
            tid = str(team["_id"])
            if tid not in club_avg:
                continue
            average = club_avg[tid]
            new_prestige = _scale_prestige(average, min_avg, max_avg)
            all_rows.append({
                "world_id": world_id,
                "team_id": tid,
                "name": team.get("name", ""),
                "country": team.get("country") or "",
                "average": average,
                "current_prestige": int(team.get("prestige") or 50),
                "new_prestige": new_prestige,
            })

    all_rows.sort(key=lambda r: (-r["new_prestige"], r["country"], r["name"]))

    print(f"{'Clube':<32} {'Pais':<14} {'Media':>7} {'Prestige atual':>15} {'Prestige novo':>14}")
    for r in all_rows:
        print(f"{r['name']:<32} {r['country']:<14} {r['average']:>7.1f} {r['current_prestige']:>15} {r['new_prestige']:>14}")

    if no_players_warnings:
        print(f"\nAviso: {len(no_players_warnings)} clube(s) sem jogadores, mantidos no valor atual:")
        for world_id, name in no_players_warnings:
            print(f"  - {name} (world_id={world_id})")

    if args.apply:
        for r in all_rows:
            await db.teams.update_one(
                {"_id": r["team_id"] if not isinstance(r["team_id"], str) else __import__("bson").ObjectId(r["team_id"])},
                {"$set": {"prestige": r["new_prestige"]}},
            )
        print(f"\n--apply: {len(all_rows)} clube(s) atualizados.")
    else:
        print("\n(somente leitura - rode com --apply para gravar)")


if __name__ == "__main__":
    asyncio.run(main())
