"""Conversao UNICA real->euro (divide por 6) dos dados brasileiros do baseline:
market_value/salary dos jogadores e balance/wage_budget/transfer_budget/
monthly_income/monthly_expenses/monthly_balance dos clubes do Brasil.

Nao mexe em: patrocinio (ja em euro), clubes nao-Brasil (ja importados em euro
do Transfermarkt), nem em nenhum save ja existente (so o snapshot-arquivo e o
espelho world_id='baseline' no Mongo).

Idempotente: um flag em manifest.json ('currency_converted_brl_to_eur') e no
documento world_id='baseline' impede rodar duas vezes.

Uso: python -m scripts.convert_brazil_baseline_to_eur
"""
import asyncio
import json
import sys

from db.connection import init_db
from models.player import Player
from models.team import Team
from scripts.base_snapshot import decode_documents, encode_documents, file_sha256, latest_snapshot

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

RATE = 6
TEAM_FINANCE_FIELDS = [
    "balance", "wage_budget", "transfer_budget",
    "monthly_income", "monthly_expenses", "monthly_balance",
]


def _divide(value, rate=RATE):
    if value is None:
        return value
    return round(value / rate)


async def convert_db_baseline_mirror():
    teams = await Team.get_pymongo_collection().find({"world_id": "baseline", "country": "Brasil"}).to_list(length=None)
    if not teams:
        print("Espelho DB: nenhum time do Brasil em world_id=baseline, pulando.")
        return
    db = Team.get_pymongo_collection().database
    team_ids = {str(t["_id"]) for t in teams}

    for team in teams:
        finances = dict(team.get("finances") or {})
        for field in TEAM_FINANCE_FIELDS:
            if field in finances and finances[field] is not None:
                finances[field] = _divide(finances[field])
        await db["teams"].update_one({"_id": team["_id"]}, {"$set": {"finances": finances}})
    print(f"Espelho DB: {len(teams)} time(s) do Brasil convertidos (finances).")

    players = await db["players"].find({"world_id": "baseline"}).to_list(length=None)
    brazil_players = [p for p in players if str(p.get("team_id")) in team_ids or str(p.get("owner_team_id")) in team_ids]
    for player in brazil_players:
        updates = {}
        if player.get("market_value") is not None:
            updates["market_value"] = _divide(player["market_value"])
        if player.get("salary") is not None:
            updates["salary"] = _divide(player["salary"])
        if updates:
            await db["players"].update_one({"_id": player["_id"]}, {"$set": updates})
    print(f"Espelho DB: {len(brazil_players)} jogador(es) do Brasil convertidos (market_value/salary).")


def convert_file_snapshot():
    snapshot_dir = latest_snapshot()
    manifest_path = snapshot_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    if manifest.get("currency_converted_brl_to_eur"):
        print("Snapshot-arquivo: ja convertido antes (flag no manifest), pulando.")
        return

    teams_path = snapshot_dir / "teams.json"
    players_path = snapshot_dir / "players.json"
    teams = decode_documents(teams_path)
    players = decode_documents(players_path)

    brazil_team_ids = {str(t["_id"]) for t in teams if (t.get("country") or "Brasil") == "Brasil"}

    teams_changed = 0
    for team in teams:
        if str(team["_id"]) not in brazil_team_ids:
            continue
        finances = team.get("finances") or {}
        for field in TEAM_FINANCE_FIELDS:
            if field in finances and finances[field] is not None:
                finances[field] = _divide(finances[field])
        teams_changed += 1

    players_changed = 0
    for player in players:
        if str(player.get("team_id")) not in brazil_team_ids and str(player.get("owner_team_id")) not in brazil_team_ids:
            continue
        if player.get("market_value") is not None:
            player["market_value"] = _divide(player["market_value"])
        if player.get("salary") is not None:
            player["salary"] = _divide(player["salary"])
        players_changed += 1

    teams_path.write_text(encode_documents(teams), encoding="utf-8")
    players_path.write_text(encode_documents(players), encoding="utf-8")

    manifest["files"]["teams"]["sha256"] = file_sha256(teams_path)
    manifest["files"]["players"]["sha256"] = file_sha256(players_path)
    manifest["currency_converted_brl_to_eur"] = True
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print(f"Snapshot-arquivo: {teams_changed} time(s) e {players_changed} jogador(es) do Brasil convertidos.")
    print(f"Manifest atualizado e marcado (currency_converted_brl_to_eur=true): {manifest_path}")


async def main():
    await init_db()
    convert_file_snapshot()
    await convert_db_baseline_mirror()


asyncio.run(main())
