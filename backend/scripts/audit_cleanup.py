"""Read-only inventory of career/test data proposed for world cleanup."""

from __future__ import annotations

import asyncio
import os
import sys

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient


COLLECTIONS = (
    "leagues",
    "matches",
    "standings",
    "player_stats",
    "transactions",
    "sponsorships",
    "transfer_proposals",
    "game_saves",
)


def value(doc: dict, field: str, fallback="—"):
    result = doc.get(field, fallback)
    return fallback if result is None else result


async def audit() -> None:
    load_dotenv()
    client = AsyncIOMotorClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))
    database = client[os.getenv("MONGO_DB", "fmengine")]
    try:
        print("COLEÇÕES CANDIDATAS À EXCLUSÃO")
        for collection_name in COLLECTIONS:
            collection = database[collection_name]
            documents = await collection.find({}).to_list(length=None)
            print(f"\n{collection_name}: {len(documents)} documento(s)")
            for doc in documents:
                identifier = str(doc.get("_id", "sem _id"))
                if collection_name == "leagues":
                    print(
                        f"  {identifier} | {value(doc, 'name')} | {value(doc, 'country')}"
                        f" div {value(doc, 'division')} | temporada {value(doc, 'season')}"
                        f" | rodadas {len(doc.get('rounds') or [])}"
                    )
                elif collection_name == "matches":
                    score = doc.get("score") or {}
                    score_text = f"{score.get('home', '?')}-{score.get('away', '?')}" if isinstance(score, dict) else str(score)
                    print(
                        f"  {identifier} | liga {value(doc, 'league_id')} rodada {value(doc, 'round_number')}"
                        f" | {value(doc, 'home_team_id')} x {value(doc, 'away_team_id')} | {score_text}"
                    )
                elif collection_name == "standings":
                    print(
                        f"  {identifier} | liga {value(doc, 'league_id')} | {value(doc, 'team_name')}"
                        f" | posição {value(doc, 'position')} | pts {value(doc, 'points')}"
                    )
                elif collection_name == "player_stats":
                    print(
                        f"  {identifier} | {value(doc, 'player_name')}"
                        f" | time {value(doc, 'current_team_id')}"
                    )
                elif collection_name == "transactions":
                    print(
                        f"  {identifier} | time {value(doc, 'team_name')}"
                        f" | {value(doc, 'type')}/{value(doc, 'category')}"
                        f" | valor {value(doc, 'amount')} | {value(doc, 'description')}"
                    )
                elif collection_name == "sponsorships":
                    print(
                        f"  {identifier} | time {value(doc, 'team_name')}"
                        f" | {value(doc, 'category')} | {value(doc, 'sponsor_name')}"
                        f" | R$ {value(doc, 'value_per_year')} | {value(doc, 'status')}"
                    )
                elif collection_name == "transfer_proposals":
                    print(
                        f"  {identifier} | jogador {value(doc, 'player_id')}"
                        f" | {value(doc, 'from_team_id')} -> {value(doc, 'to_team_id')}"
                        f" | {value(doc, 'offer_type')} | {value(doc, 'status')}"
                    )
                elif collection_name == "game_saves":
                    print(
                        f"  {identifier} | {value(doc, 'save_name')}"
                        f" | time {value(doc, 'user_team_name')} | liga {value(doc, 'league_id')}"
                    )

        teams = await database["teams"].find({}).sort("name", 1).to_list(length=None)
        print("\nFINANÇAS EMBUTIDAS EM TEAMS (não são coleção separada)")
        for team in teams:
            finances = team.get("finances") or {}
            print(
                f"  {value(team, 'name')} | saldo {value(finances, 'balance', 0)}"
                f" | orçamento salarial {value(finances, 'wage_budget', 0)}"
                f" | orçamento transferências {value(finances, 'transfer_budget', 0)}"
                f" | receita/despesa mensal {value(finances, 'monthly_income', 0)}"
                f"/{value(finances, 'monthly_expenses', 0)}"
                f" | patrocínios {len(finances.get('sponsorship_ids') or [])}"
            )

        print("\nESTADO RELACIONADO (não incluído na exclusão sem confirmação explícita)")
        for collection_name in (
            "notifications", "opponent_state", "training_team", "user_team",
            "game_states", "youth_academies", "staff", "sponsors",
        ):
            count = await database[collection_name].count_documents({})
            print(f"  {collection_name}: {count}")
    finally:
        client.close()


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(audit())
