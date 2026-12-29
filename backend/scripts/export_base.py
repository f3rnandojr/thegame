"""Export the base clubs, players, coaches and leagues without DB writes."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

from base_snapshot import COLLECTIONS, SNAPSHOT_ROOT, encode_documents, file_sha256


async def export(version: str | None) -> None:
    load_dotenv()
    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    mongo_db = os.getenv("MONGO_DB", "fmengine")
    version = version or datetime.now(timezone.utc).strftime("v%Y%m%dT%H%M%SZ")
    if not version.startswith("v"):
        version = f"v{version}"
    target = (SNAPSHOT_ROOT / version).resolve()
    if SNAPSHOT_ROOT.resolve() not in target.parents:
        raise ValueError("Versao inválida.")

    client = AsyncIOMotorClient(mongo_uri)
    try:
        database = client[mongo_db]
        exported = {}
        for collection in COLLECTIONS:
            exported[collection] = await database[collection].find({}).sort("_id", 1).to_list(length=None)

        target.mkdir(parents=True, exist_ok=False)
        manifest = {
            "format_version": 1,
            "snapshot_version": version,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "source_database": mongo_db,
            "baseline_status": "captured-current-database; pristine-state-not-verified",
            "collections": list(COLLECTIONS),
            "files": {},
        }
        for collection in COLLECTIONS:
            documents = exported[collection]
            file_path = target / f"{collection}.json"
            file_path.write_text(encode_documents(documents), encoding="utf-8", newline="\n")
            manifest["files"][collection] = {
                "count": len(documents),
                "sha256": file_sha256(file_path),
            }
        (target / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    finally:
        client.close()
    print(f"Exportado: {target}")
    for collection in COLLECTIONS:
        print(f"  {collection}: {manifest['files'][collection]['count']} documentos")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", help="Identificador do snapshot; padrão: timestamp UTC")
    args = parser.parse_args()
    asyncio.run(export(args.version))


if __name__ == "__main__":
    main()
