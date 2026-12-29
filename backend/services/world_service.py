"""Create an isolated career world from the versioned base snapshot."""

from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from datetime import datetime

from bson import ObjectId

from models.coach import Coach
from models.game_save import GameSave
from models.game_state import GameState
from models.league import League
from models.player import Player
from models.stadium import Stadium
from models.standings import Standings
from models.team import Team
from scripts.base_snapshot import latest_snapshot, load_snapshot
from services.contract_rules import auto_renew_club_sponsorships
from services.league_service import create_league_with_calendar


def _new_ids(documents: list[dict]) -> dict[str, ObjectId]:
    return {str(doc["_id"]): ObjectId() for doc in documents if doc.get("_id") is not None}


async def create_world_from_baseline() -> tuple[GameSave, list[League]]:
    """Clone immutable snapshot data and create this world's initial leagues."""
    snapshot = load_snapshot(latest_snapshot())
    teams, players, coaches = (deepcopy(snapshot[name]) for name in ("teams", "players", "coaches"))
    stadiums = deepcopy(snapshot.get("stadiums", []))

    team_ids = _new_ids(teams)
    player_ids = _new_ids(players)
    coach_ids = _new_ids(coaches)
    stadium_ids = _new_ids(stadiums)
    assigned_coach_reputation = {
        str(team["coach_id"]): max(0, min(100, int(team.get("prestige") or 50)))
        for team in teams
        if team.get("coach_id")
    }

    save = GameSave(save_name="Novo Save", season="2026", current_round=1)
    await save.insert()
    world_id = str(save.id)
    save.world_id = world_id
    await save.replace()

    for team in teams:
        old_id = str(team["_id"])
        team["_id"] = team_ids[old_id]
        team["world_id"] = world_id
        if team.get("coach_id"):
            team["coach_id"] = str(coach_ids[str(team["coach_id"])])
        for key in ("starter_ids", "bench_ids"):
            team[key] = [str(player_ids[str(pid)]) for pid in team.get(key, []) if str(pid) in player_ids]
        stadium_id = team.get("stadium_id")
        team["stadium_id"] = str(stadium_ids[str(stadium_id)]) if stadium_id and str(stadium_id) in stadium_ids else None
        division = int(team.get("division") or 1)
        prestige = int(team.get("prestige") or 50)
        team["season_goal"] = (
            ("title" if division == 1 else "promotion") if prestige >= 70
            else "mid_table" if prestige >= 45
            else "avoid_relegation"
        )
        team["board_confidence"] = 60
        team["fan_confidence"] = 60
        team["coach_grace_games_left"] = 3
        team["ultimatum_games_left"] = None

    for player in players:
        player["_id"] = player_ids[str(player["_id"])]
        player["world_id"] = world_id
        for key in ("team_id", "owner_team_id"):
            if player.get(key) and str(player[key]) in team_ids:
                player[key] = str(team_ids[str(player[key])])

    assigned_coach_ids = {str(team["coach_id"]) for team in teams if team.get("coach_id")}
    for coach in coaches:
        source_coach_id = str(coach["_id"])
        coach["_id"] = coach_ids[source_coach_id]
        coach["world_id"] = world_id
        source_reputation = coach.get("reputation")
        if source_reputation is None:
            source_reputation = assigned_coach_reputation.get(source_coach_id, 50)
        coach["reputation"] = max(0, min(100, int(source_reputation or 0)))
        coach["is_user_manager"] = False
        coach["available"] = str(coach["_id"]) not in assigned_coach_ids

    for stadium in stadiums:
        old_id = str(stadium["_id"])
        stadium["_id"] = stadium_ids[old_id]
        stadium["world_id"] = world_id
        if stadium.get("team_id") and str(stadium["team_id"]) in team_ids:
            stadium["team_id"] = str(team_ids[str(stadium["team_id"])])
        stadium["league_id"] = None

    try:
        await Team.get_pymongo_collection().insert_many(teams)
        await Player.get_pymongo_collection().insert_many(players)
        await Coach.get_pymongo_collection().insert_many(coaches)
        if stadiums:
            await Stadium.get_pymongo_collection().insert_many(stadiums)
    except Exception:
        raise

    grouped: dict[tuple[str, int], list[str]] = defaultdict(list)
    cloned_team_names = {}
    for source in snapshot["teams"]:
        old_id = str(source["_id"])
        new_id = str(team_ids[old_id])
        division = source.get("division")
        country = source.get("country") or "Brasil"
        if division is not None:
            grouped[(country, int(division))].append(new_id)
        cloned_team_names[new_id] = source.get("name", "Time")

    leagues = []
    for (country, division), ids in sorted(grouped.items()):
        if len(ids) < 2:
            continue
        series = "A" if division == 1 else "B" if division == 2 else str(division)
        name = f"Campeonato Brasileiro Serie {series} 2026" if country == "Brasil" else f"{country} Divisao {division} 2026"
        try:
            league = await create_league_with_calendar(
                name=name, season="2026", country=country, division=division,
                team_ids=ids, world_id=world_id,
            )
        except Exception:
            raise
        league.status = "active"
        await league.replace()
        leagues.append(league)

    leagues.sort(key=lambda league: (league.country, league.division))
    if not leagues:
        raise RuntimeError("O snapshot-base nao possui times suficientes para criar ligas.")

    primary = next((league for league in leagues if league.country == "Brasil" and league.division == 2), leagues[0])
    save.league_id = str(primary.id)
    save.updated_at = datetime.utcnow()
    await save.replace()
    await GameState(world_id=world_id, user_id="default", current_season=2026).insert()
    await auto_renew_club_sponsorships(world_id, "2026", [str(team_id) for team_id in team_ids.values()])
    return save, leagues
