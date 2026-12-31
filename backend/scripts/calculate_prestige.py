"""CLI manual para recalcular/inspecionar o prestige dos clubes (baseline ou
qualquer world_id), reaproveitando services/prestige_service.py — o mesmo
calculo que agora roda automaticamente na criacao do save e na importacao de
clubes.

Uso:
    python scripts/calculate_prestige.py                 (so mostra a tabela do baseline)
    python scripts/calculate_prestige.py --apply         (grava)
    python scripts/calculate_prestige.py --world-id <id> (restringe a 1 world_id)
"""

from __future__ import annotations

import argparse
import asyncio
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from db.connection import init_db
from models.team import Team
from services.prestige_service import recalculate_world_prestige


async def _world_ids(only_world_id: str | None) -> list[str]:
    if only_world_id:
        return [only_world_id]
    return sorted(await Team.distinct("world_id"))


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Grava o prestige calculado (sem isso, so mostra a tabela, sem gravar).")
    parser.add_argument("--world-id", default=None, help="Restringe o calculo/gravacao a um unico world_id (padrao: so 'baseline').")
    args = parser.parse_args()

    await init_db()
    world_ids = await _world_ids(args.world_id or "baseline")

    if not args.apply:
        # Modo so-leitura: calcula sem gravar, revertendo o que recalculate_world_prestige grava.
        snapshots = {}
        for world_id in world_ids:
            teams = await Team.find(Team.world_id == world_id).to_list()
            snapshots[world_id] = {str(t.id): int(t.prestige or 50) for t in teams}

    all_rows: list[dict] = []
    for world_id in world_ids:
        rows = await recalculate_world_prestige(world_id)
        for row in rows:
            row["world_id"] = world_id
        all_rows.extend(rows)

    if not args.apply:
        from bson import ObjectId
        for world_id, original in snapshots.items():
            for team_id, prestige in original.items():
                await Team.get_pymongo_collection().update_one(
                    {"_id": ObjectId(team_id)}, {"$set": {"prestige": prestige}},
                )

    all_rows.sort(key=lambda r: (-r["new_prestige"], r["country"] or "", r["name"]))
    print(f"{'Clube':<32} {'Pais':<14} {'Media':>7} {'Calculado':>10} {'Novo (c/ override)':>19}")
    for r in all_rows:
        tag = " *" if r["override"] else ""
        print(f"{r['name']:<32} {(r['country'] or ''):<14} {r['average']:>7.1f} {r['calculated_prestige']:>10} {r['new_prestige']:>17}{tag}")
    if any(r["override"] for r in all_rows):
        print("\n* ajuste manual por tradicao (scripts/prestige_overrides.json), sobrepondo o valor calculado.")

    print("\n--apply gravou no banco." if args.apply else "\n(somente leitura - rode com --apply para gravar)")


if __name__ == "__main__":
    asyncio.run(main())
