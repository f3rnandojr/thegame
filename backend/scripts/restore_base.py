"""Replace the base collections present in a validated snapshot."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

from base_snapshot import COLLECTIONS, SNAPSHOT_ROOT, broken_references, latest_snapshot, load_snapshot, snapshot_path


async def restore(path, confirmed: bool) -> None:
    if not confirmed:
        raise SystemExit("Restauração cancelada: passe --confirm para substituir as quatro coleções.")
    data = load_snapshot(path)
    issues = broken_references(data)
    broken = [issue for issue in issues if "não verificadas:" not in issue]
    if broken:
        raise SystemExit("Snapshot contém referências quebradas; nada foi alterado:\n" + "\n".join(broken))

    load_dotenv()
    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    mongo_db = os.getenv("MONGO_DB", "fmengine")
    client = AsyncIOMotorClient(mongo_uri)
    try:
        database = client[mongo_db]
        # Validation completes before the first write. Only collections in the snapshot are replaced.
        for collection in data:
            await database[collection].delete_many({})
            documents = data[collection]
            if documents:
                await database[collection].insert_many(documents, ordered=True)
    finally:
        client.close()
    print(f"Restaurado {path.name} em {mongo_db}.")
    for collection in data:
        print(f"  {collection}: {len(data[collection])} documentos")
    if issues:
        for issue in issues:
            print(f"  INFO: {issue}")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", nargs="?", help="Versão; padrão: snapshot mais recente")
    parser.add_argument("--confirm", action="store_true", help="Confirma substituir as coleções presentes no snapshot")
    args = parser.parse_args()
    path = latest_snapshot() if not args.version else snapshot_path(args.version)
    if SNAPSHOT_ROOT.resolve() not in path.resolve().parents:
        raise SystemExit("O snapshot precisa estar dentro da pasta de dados-base.")
    asyncio.run(restore(path, args.confirm))


if __name__ == "__main__":
    main()
