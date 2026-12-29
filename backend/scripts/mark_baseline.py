"""Mark snapshot-owned clubs, players, coaches and stadiums as immutable baseline."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

from bson import ObjectId
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

from base_snapshot import latest_snapshot, load_snapshot, snapshot_path


BASE_COLLECTIONS = ("teams", "players", "coaches", "stadiums")


async def mark(version: str | None) -> None:
    load_dotenv()
    path = latest_snapshot() if not version else snapshot_path(version)
    snapshot = load_snapshot(path)
    uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    database_name = os.getenv("MONGO_DB", "fmengine")
    client = AsyncIOMotorClient(uri)
    try:
        database = client[database_name]
        for name in BASE_COLLECTIONS:
            ids = [doc["_id"] for doc in snapshot.get(name, []) if isinstance(doc.get("_id"), ObjectId)]
            result = await database[name].update_many(
                {"_id": {"$in": ids}, "world_id": {"$in": ["legacy", None]}},
                {"$set": {"world_id": "baseline"}},
            )
            baseline_count = await database[name].count_documents({"_id": {"$in": ids}, "world_id": "baseline"})
            print(f"{name}: marcados={result.modified_count}; baseline_no_snapshot={baseline_count}/{len(ids)}")
            if baseline_count != len(ids):
                raise RuntimeError(f"Nem todos os documentos de {name} foram marcados; revise os IDs antes de continuar.")
    finally:
        client.close()


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", nargs="?", help="Snapshot version; default is latest")
    asyncio.run(mark(parser.parse_args().version))


if __name__ == "__main__":
    main()
