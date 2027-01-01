"""Create an isolated career world from the versioned base snapshot."""

from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from datetime import datetime

from bson import ObjectId
from beanie.operators import In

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
from services.europe_lab_service import EUROPE_COUNTRIES
from services.prestige_service import recalculate_world_prestige


MIN_TEAMS_PER_DIVISION = 2

# Mundo-fonte europeu, imutavel, reconstruido por scripts/build_europe_baseline.py.
# "Novo Jogo" clona Brasil do baseline-arquivo e paises europeus daqui -- nunca
# mais de um save ao vivo qualquer.
EUROPE_BASELINE_WORLD_ID = "europe_baseline"


def _new_ids(documents: list[dict]) -> dict[str, ObjectId]:
    return {str(doc["_id"]): ObjectId() for doc in documents if doc.get("_id") is not None}


async def resolve_new_game_source_world_id() -> str:
    """Save usado como fonte de países/clubes para "Novo Jogo". Diferente de
    resolve_source_world_id (que pega o save mais recente, usado pelo
    Laboratório): aqui escolhemos o save com mais países/divisões cobertos,
    para não quebrar quando o save mais recente do jogador foi criado já
    filtrado por país (ex.: só Inglaterra) e não tem mais todos os países."""
    saves = await GameSave.find(GameSave.save_name != "Novo Save").to_list()
    if not saves:
        save = await GameSave.find_all().sort("-updated_at").first_or_none()
        return save.world_id if save else "legacy"

    best_world_id = saves[0].world_id
    best_group_count = -1
    for save in saves:
        grouped = await _live_leagues_by_group(save.world_id)
        group_count = sum(1 for league in grouped.values() if len(league.teams) >= MIN_TEAMS_PER_DIVISION)
        if group_count > best_group_count:
            best_group_count = group_count
            best_world_id = save.world_id
    return best_world_id


async def _live_leagues_by_group(source_world_id: str) -> dict[tuple[str, int], League]:
    """The one real league per (country, division) in a world — same tie-break
    `load_europe_leagues` uses (largest league wins), so this matches what the
    Lab's Europe simulation and `create_europe_leagues.py` actually curated."""
    leagues = await League.find(League.world_id == source_world_id).to_list()
    grouped: dict[tuple[str, int], League] = {}
    for league in leagues:
        key = (league.country or "Brasil", int(league.division or 1))
        current = grouped.get(key)
        if current is None or len(league.teams) > len(current.teams):
            grouped[key] = league
    return grouped


async def describe_live_countries(source_world_id: str) -> dict:
    """Preview of which (country, division) leagues already exist in a live world
    (e.g. the player's own save) and have enough clubs to be offered in Novo Jogo."""
    grouped = await _live_leagues_by_group(source_world_id)
    by_country: dict[str, dict] = {}
    excluded: list[dict] = []
    for (country, division), league in sorted(grouped.items()):
        count = len(league.teams)
        eligible = count >= MIN_TEAMS_PER_DIVISION
        entry = by_country.setdefault(country, {"country": country, "divisions": [], "eligible": False})
        entry["divisions"].append({"division": division, "team_count": count, "eligible": eligible})
        if eligible:
            entry["eligible"] = True
        else:
            excluded.append({
                "country": country, "division": division, "team_count": count,
                "reason": f"apenas {count} clube(s); minimo de {MIN_TEAMS_PER_DIVISION} para formar campeonato",
            })
    countries = sorted(by_country.values(), key=lambda item: item["country"])
    for item in countries:
        item["divisions"].sort(key=lambda d: d["division"])
    return {"countries": countries, "excluded": excluded}


async def live_country_clubs(source_world_id: str) -> dict[str, list[dict]]:
    """Clubs per country, limited to the curated leagues (same clubs the Lab
    uses), with the fields the Novo Jogo club picker needs."""
    grouped = await _live_leagues_by_group(source_world_id)
    team_ids_by_country: dict[str, set[str]] = defaultdict(set)
    division_by_team: dict[str, int] = {}
    for (country, division), league in grouped.items():
        if len(league.teams) < MIN_TEAMS_PER_DIVISION:
            continue
        team_ids_by_country[country].update(league.teams)
        for team_id in league.teams:
            division_by_team[team_id] = division

    clubs_by_country: dict[str, list[dict]] = {}
    for country, team_ids in team_ids_by_country.items():
        teams = await Team.find(Team.world_id == source_world_id, In(Team.id, [ObjectId(tid) for tid in team_ids])).to_list()
        clubs = []
        for team in teams:
            player_count = await Player.find(Player.world_id == source_world_id, Player.team_id == str(team.id)).count()
            clubs.append({
                "name": team.name,
                "division": division_by_team.get(str(team.id), team.division),
                "prestige": int(team.prestige or 50),
                "logo_url": team.logo_url,
                "player_count": player_count,
            })
        clubs.sort(key=lambda c: (-c["prestige"], c["name"]))
        clubs_by_country[country] = clubs
    return clubs_by_country


def _describe_countries_from_teams(teams: list[dict]) -> dict:
    grouped: dict[tuple[str, int], int] = defaultdict(int)
    for team in teams:
        division = team.get("division")
        country = team.get("country") or "Brasil"
        if division is not None:
            grouped[(country, int(division))] += 1

    by_country: dict[str, dict] = {}
    excluded: list[dict] = []
    for (country, division), count in sorted(grouped.items()):
        entry = by_country.setdefault(country, {"country": country, "divisions": [], "eligible": False})
        eligible = count >= MIN_TEAMS_PER_DIVISION
        entry["divisions"].append({"division": division, "team_count": count, "eligible": eligible})
        if eligible:
            entry["eligible"] = True
        else:
            excluded.append({
                "country": country, "division": division, "team_count": count,
                "reason": f"apenas {count} clube(s); minimo de {MIN_TEAMS_PER_DIVISION} para formar campeonato",
            })

    countries = sorted(by_country.values(), key=lambda item: item["country"])
    for item in countries:
        item["divisions"].sort(key=lambda d: d["division"])
    return {"countries": countries, "excluded": excluded}


def describe_baseline_countries() -> dict:
    """Read-only preview of which (country, division) groups in the baseline snapshot
    have enough clubs to form a championship, and which are left out and why."""
    snapshot = load_snapshot(latest_snapshot())
    return _describe_countries_from_teams(snapshot["teams"])


async def _europe_baseline_teams() -> list[dict]:
    return await Team.get_pymongo_collection().find({"world_id": EUROPE_BASELINE_WORLD_ID}).to_list(length=None)


async def describe_new_game_countries() -> dict:
    """Preview for Novo Jogo: Brasil do baseline-arquivo + paises europeus do
    mundo-fonte europeu imutavel -- nunca de um save ao vivo qualquer."""
    file_snapshot = load_snapshot(latest_snapshot())
    brazil_teams = [t for t in file_snapshot["teams"] if (t.get("country") or "Brasil") == "Brasil"]
    europe_teams = await _europe_baseline_teams()
    merged = _describe_countries_from_teams(brazil_teams + europe_teams)
    return merged


async def new_game_country_clubs() -> dict[str, list[dict]]:
    """Clubs per country for the Novo Jogo club picker, same sources as
    describe_new_game_countries (file baseline for Brasil, europe_baseline
    for European countries)."""
    file_snapshot = load_snapshot(latest_snapshot())
    brazil_teams = [t for t in file_snapshot["teams"] if (t.get("country") or "Brasil") == "Brasil"]
    europe_teams = await _europe_baseline_teams()

    by_country: dict[str, list[dict]] = defaultdict(list)
    for team in brazil_teams + europe_teams:
        country = team.get("country") or "Brasil"
        player_count = 0
        if team.get("starter_ids") or team.get("bench_ids"):
            player_count = len(team.get("starter_ids") or []) + len(team.get("bench_ids") or [])
        by_country[country].append({
            "name": team.get("name"),
            "division": int(team.get("division") or 1),
            "prestige": int(team.get("prestige") or 50),
            "logo_url": team.get("logo_url"),
            "player_count": player_count,
        })
    for country, clubs in by_country.items():
        clubs.sort(key=lambda c: (-c["prestige"], c["name"]))
    return dict(by_country)


async def create_new_game_world(countries: list[str] | None = None) -> tuple[GameSave, list[League]]:
    """Novo Jogo: Brasil vem do baseline-arquivo, paises europeus vem do
    mundo-fonte europeu imutavel (nunca de um save ao vivo qualquer)."""
    wanted = set(countries) if countries else None
    want_brazil = wanted is None or "Brasil" in wanted
    want_europe_countries = (
        EUROPE_COUNTRIES if wanted is None else [c for c in EUROPE_COUNTRIES if c in wanted]
    )

    teams: list[dict] = []
    players: list[dict] = []
    coaches: list[dict] = []
    stadiums: list[dict] = []

    if want_brazil:
        file_snapshot = load_snapshot(latest_snapshot())
        brazil_teams = [t for t in file_snapshot["teams"] if (t.get("country") or "Brasil") == "Brasil"]
        brazil_ids = {str(t["_id"]) for t in brazil_teams}
        teams.extend(brazil_teams)
        players.extend([
            p for p in file_snapshot["players"]
            if str(p.get("team_id")) in brazil_ids or str(p.get("owner_team_id")) in brazil_ids
        ])
        brazil_coach_ids = {str(t["coach_id"]) for t in brazil_teams if t.get("coach_id")}
        coaches.extend([c for c in file_snapshot["coaches"] if str(c["_id"]) in brazil_coach_ids or c.get("available")])
        brazil_stadium_ids = {str(t["stadium_id"]) for t in brazil_teams if t.get("stadium_id")}
        stadiums.extend([s for s in file_snapshot.get("stadiums", []) if str(s["_id"]) in brazil_stadium_ids])

    if want_europe_countries:
        europe_snapshot = await _load_live_snapshot(EUROPE_BASELINE_WORLD_ID)
        europe_teams = [t for t in europe_snapshot["teams"] if t.get("country") in want_europe_countries]
        europe_ids = {str(t["_id"]) for t in europe_teams}
        teams.extend(europe_teams)
        players.extend([
            p for p in europe_snapshot["players"]
            if str(p.get("team_id")) in europe_ids or str(p.get("owner_team_id")) in europe_ids
        ])
        europe_coach_ids = {str(t["coach_id"]) for t in europe_teams if t.get("coach_id")}
        coaches.extend([c for c in europe_snapshot["coaches"] if str(c["_id"]) in europe_coach_ids or c.get("available")])
        europe_stadium_ids = {str(t["stadium_id"]) for t in europe_teams if t.get("stadium_id")}
        stadiums.extend([s for s in europe_snapshot.get("stadiums", []) if str(s["_id"]) in europe_stadium_ids])

    if not teams:
        raise RuntimeError("Nenhum pais valido selecionado para o novo save.")

    snapshot = {"teams": teams, "players": players, "coaches": coaches, "stadiums": stadiums}
    return await _clone_world(snapshot)


async def _load_live_snapshot(source_world_id: str) -> dict[str, list[dict]]:
    """Same shape as a baseline snapshot, pulled live from a world's own collections."""
    teams = await Team.get_pymongo_collection().find({"world_id": source_world_id}).to_list(length=None)
    players = await Player.get_pymongo_collection().find({"world_id": source_world_id}).to_list(length=None)
    coaches = await Coach.get_pymongo_collection().find({"world_id": source_world_id}).to_list(length=None)
    stadiums = await Stadium.get_pymongo_collection().find({"world_id": source_world_id}).to_list(length=None)
    return {"teams": teams, "players": players, "coaches": coaches, "stadiums": stadiums}


async def create_world_from_live_source(source_world_id: str, countries: list[str] | None = None) -> tuple[GameSave, list[League]]:
    """Clone clubs/players/coaches from an existing world (e.g. the player's own save),
    limited to the curated leagues the Lab already uses for each country/division.

    When `countries` is given, only those countries' leagues are cloned (every
    division of each), plus every free/available coach regardless of country.
    """
    grouped = await _live_leagues_by_group(source_world_id)
    wanted = set(countries) if countries else None
    allowed_team_ids: set[str] = set()
    for (country, _division), league in grouped.items():
        if len(league.teams) < MIN_TEAMS_PER_DIVISION:
            continue
        if wanted is not None and country not in wanted:
            continue
        allowed_team_ids.update(str(tid) for tid in league.teams)
    snapshot = await _load_live_snapshot(source_world_id)
    return await _clone_world(snapshot, allowed_team_ids)


async def create_world_from_baseline(countries: list[str] | None = None) -> tuple[GameSave, list[League]]:
    """Clone immutable snapshot data and create this world's initial leagues.

    When `countries` is given, only clubs/players/coaches from those countries are cloned
    (plus every free/available coach, regardless of country). All divisions of each
    selected country are included.
    """
    snapshot = load_snapshot(latest_snapshot())
    allowed_team_ids = None
    if countries:
        wanted = set(countries)
        allowed_team_ids = {
            str(team["_id"]) for team in snapshot["teams"] if (team.get("country") or "Brasil") in wanted
        }
    return await _clone_world(snapshot, allowed_team_ids)


async def _clone_world(snapshot: dict, allowed_team_ids: set[str] | None = None) -> tuple[GameSave, list[League]]:
    teams, players, coaches = (deepcopy(snapshot[name]) for name in ("teams", "players", "coaches"))
    stadiums = deepcopy(snapshot.get("stadiums", []))

    if allowed_team_ids is not None:
        teams = [team for team in teams if str(team.get("_id")) in allowed_team_ids]
        kept_team_ids = {str(team["_id"]) for team in teams}
        players = [
            player for player in players
            if str(player.get("team_id")) in kept_team_ids or str(player.get("owner_team_id")) in kept_team_ids
        ]
        kept_stadium_ids = {str(team["stadium_id"]) for team in teams if team.get("stadium_id")}
        stadiums = [stadium for stadium in stadiums if str(stadium.get("_id")) in kept_stadium_ids]
        kept_coach_ids = {str(team["coach_id"]) for team in teams if team.get("coach_id")}
        coaches = [
            coach for coach in coaches
            if str(coach["_id"]) in kept_coach_ids or coach.get("available")
        ]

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

    grouped: dict[tuple[str, int], list[str]] = defaultdict(list)
    cloned_team_names = {}
    for team in teams:
        old_id = str(team["_id"])
        new_id = str(team_ids[old_id])
        division = team.get("division")
        country = team.get("country") or "Brasil"
        if country in EUROPE_COUNTRIES:
            profile = team.get("transfer_profile") or {}
            markets = list(profile.get("preferred_market") or ["domestic", "latam"])
            if "europe" not in markets:
                markets.append("europe")
            team["transfer_profile"] = {**profile, "preferred_market": markets}
        if division is not None:
            grouped[(country, int(division))].append(new_id)
        cloned_team_names[new_id] = team.get("name", "Time")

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

    leagues = []
    for (country, division), ids in sorted(grouped.items()):
        if len(ids) < MIN_TEAMS_PER_DIVISION:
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

    from services.match_schedule_service import redistribute_unplayed_rounds
    await redistribute_unplayed_rounds(world_id, "2026")

    primary = next((league for league in leagues if league.country == "Brasil" and league.division == 2), leagues[0])
    save.league_id = str(primary.id)
    save.updated_at = datetime.utcnow()
    await save.replace()
    await GameState(world_id=world_id, user_id="default", current_season=2026).insert()
    await recalculate_world_prestige(world_id)
    await auto_renew_club_sponsorships(world_id, "2026", [str(team_id) for team_id in team_ids.values()])

    # Patrocinios deste mundo acabaram de ser negociados (prestige-based);
    # monthly_income/wage_budget herdados da fonte nao valem mais -- recalcula
    # com os dados reais deste mundo, sem tocar no saldo.
    from routes.finance_route import refresh_team_finance_snapshot
    season_start = datetime(2026, 1, 1)
    for team_id in team_ids.values():
        team_doc = await Team.get(team_id)
        if team_doc:
            await refresh_team_finance_snapshot(team_doc, season_start)

    return save, leagues
