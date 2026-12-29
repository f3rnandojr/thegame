"""Clear the sole currently injured player, refusing ambiguous data."""

from __future__ import annotations

import asyncio
import os
import sys

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient


async def main() -> None:
    load_dotenv()
    client = AsyncIOMotorClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))
    database = client[os.getenv("MONGO_DB", "fmengine")]
    try:
        players = await database["players"].find({"is_injured": True}).to_list(length=None)
        if len(players) != 1:
            raise RuntimeError(f"Esperava exatamente 1 jogador lesionado; encontrei {len(players)}. Nada foi alterado.")
        player = players[0]
        result = await database["players"].update_one(
            {"_id": player["_id"], "is_injured": True},
            {"$set": {"is_injured": False, "injury_rounds_left": 0, "current_injury": None}},
        )
        if result.modified_count != 1:
            raise RuntimeError("O registro mudou antes da gravação; lesão não foi limpa.")
        print(f"Lesão zerada: {player.get('name', player['_id'])}")
    finally:
        client.close()


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())
