"""Shared helpers for versioned MongoDB base-world snapshots."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from bson import json_util


COLLECTIONS = ("teams", "players", "coaches", "stadiums", "leagues")
SNAPSHOT_ROOT = Path(__file__).resolve().parents[1] / "data" / "base"


def snapshot_path(version: str) -> Path:
    path = (SNAPSHOT_ROOT / version).resolve()
    if SNAPSHOT_ROOT.resolve() not in path.parents:
        raise ValueError("Versao invalida.")
    return path


def latest_snapshot() -> Path:
    versions = sorted(
        (
            path for path in SNAPSHOT_ROOT.glob("v*")
            if path.is_dir() and (path / "manifest.json").is_file()
        ),
        key=lambda path: path.name,
    )
    if not versions:
        raise FileNotFoundError(f"Nenhum snapshot encontrado em {SNAPSHOT_ROOT}")
    return versions[-1]


def encode_documents(documents: list[dict[str, Any]]) -> str:
    return json_util.dumps(documents, indent=2, sort_keys=True) + "\n"


def decode_documents(path: Path) -> list[dict[str, Any]]:
    value = json_util.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, list) or any(not isinstance(doc, dict) for doc in value):
        raise ValueError(f"Formato inválido: {path}")
    return value


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_snapshot(path: Path) -> dict[str, list[dict[str, Any]]]:
    manifest_path = path / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifesto ausente: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    result = {}
    for collection in COLLECTIONS:
        file_path = path / f"{collection}.json"
        expected_hash = manifest.get("files", {}).get(collection, {}).get("sha256")
        if collection == "stadiums" and not expected_hash and not file_path.exists():
            continue
        if not expected_hash or file_sha256(file_path) != expected_hash:
            raise ValueError(f"Hash ausente ou divergente em {file_path}")
        documents = decode_documents(file_path)
        expected_count = manifest["files"][collection].get("count")
        if len(documents) != expected_count:
            raise ValueError(f"Contagem divergente em {file_path}")
        result[collection] = documents
    return result


def identifier_set(documents: list[dict[str, Any]]) -> set[str]:
    return {str(doc["_id"]) for doc in documents if "_id" in doc}


def broken_references(data: dict[str, list[dict[str, Any]]]) -> list[str]:
    issues: list[str] = []
    teams = data["teams"]
    players = data["players"]
    coaches = data["coaches"]
    stadiums = data.get("stadiums", [])
    leagues = data["leagues"]
    team_ids = identifier_set(teams)
    player_ids = identifier_set(players)
    coach_ids = identifier_set(coaches)
    stadium_ids = identifier_set(stadiums)
    players_by_id = {str(player["_id"]): player for player in players if "_id" in player}

    if len(team_ids) != len(teams):
        issues.append("teams: documento sem _id ou _id duplicado")
    if len(player_ids) != len(players):
        issues.append("players: documento sem _id ou _id duplicado")
    if len(coach_ids) != len(coaches):
        issues.append("coaches: documento sem _id ou _id duplicado")
    if len(identifier_set(leagues)) != len(leagues):
        issues.append("leagues: documento sem _id ou _id duplicado")

    for team in teams:
        team_name = team.get("name", str(team.get("_id")))
        coach_id = team.get("coach_id")
        if coach_id and str(coach_id) not in coach_ids:
            issues.append(f"time {team_name}: treinador {coach_id} não existe")
        stadium_id = team.get("stadium_id")
        if stadium_id and stadiums and str(stadium_id) not in stadium_ids:
            issues.append(f"team {team_name}: stadium {stadium_id} is missing")
        for field in ("starter_ids", "bench_ids"):
            ids = [str(value) for value in team.get(field, [])]
            if len(ids) != len(set(ids)):
                issues.append(f"time {team_name}: IDs repetidos em {field}")
            for player_id in ids:
                if player_id not in player_ids:
                    issues.append(f"time {team_name}: jogador {player_id} em {field} não existe")
                elif str(players_by_id[player_id].get("team_id")) != str(team.get("_id")):
                    issues.append(f"time {team_name}: jogador {player_id} em {field} aponta para outro time")

    for player in players:
        name = player.get("name", str(player.get("_id")))
        for field in ("team_id", "owner_team_id"):
            team_id = player.get(field)
            if team_id and str(team_id) not in team_ids:
                issues.append(f"jogador {name}: {field} {team_id} não aponta para um time")

    unverified_match_refs = 0
    unverified_stadium_refs = 0
    for league in leagues:
        league_name = league.get("name", str(league.get("_id")))
        for team_id in league.get("teams", []):
            if str(team_id) not in team_ids:
                issues.append(f"liga {league_name}: time {team_id} não existe")
        for round_item in league.get("rounds", []):
            for match in round_item.get("matches", []):
                for field in ("home_team_id", "away_team_id"):
                    team_id = match.get(field)
                    if team_id and str(team_id) not in team_ids:
                        issues.append(f"liga {league_name}: {field} {team_id} não existe")
                if match.get("match_id"):
                    unverified_match_refs += 1
    for stadium in stadiums:
        team_id = stadium.get("team_id")
        if team_id and str(team_id) not in team_ids:
            issues.append(f"stadium {stadium.get('name', stadium.get('_id'))}: team {team_id} is missing")
    if not stadiums:
        unverified_stadium_refs = sum(1 for team in teams if team.get("stadium_id"))
    if unverified_match_refs or unverified_stadium_refs:
        issues.append(
            f"referências externas não verificadas: {unverified_match_refs} match_id (coleção matches fora do snapshot), "
            f"{unverified_stadium_refs} stadium_id (coleção stadiums fora do snapshot)"
        )
    return issues
