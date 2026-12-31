import asyncio
import secrets
from collections import defaultdict
from contextvars import ContextVar
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field

from engine.simulation import seeded_simulation, simulate_match
from models.coach import Coach
from models.game_save import GameSave
from models.league import League
from models.player import Player
from models.simulation_run import SimulationRun
from models.team import Team
from routes.league_route import apply_cpu_lineup_rotation
from services.league_service import generate_calendar

router = APIRouter(prefix="/lab", tags=["simulation-lab"])
_PLAYER_BY_ID: ContextVar[dict] = ContextVar("lab_player_cache", default={})
_CANCEL_EVENTS: dict[str, asyncio.Event] = {}
_RUN_WORLD_IDS = ("lab", "baseline", "lab_europe")  # baseline rows are historical lab runs
_LAB_SOURCE_WORLD = "baseline"

# As 5 principais ligas europeias, isoladas do Brasileirão: não disputam entre
# si nem com a Champions League do Brasil (que não existe) — top 4 de cada
# uma delas forma o grupo da Champions League europeia.
EUROPE_COUNTRIES = ["Inglaterra", "Alemanha", "Itália", "Espanha", "França"]
EUROPE_CL_SLOTS_PER_LEAGUE = 4


class LabSimulationRequest(BaseModel):
    seasons: int = Field(default=100, ge=1, le=1000)
    seed: Optional[int] = None
    label: Optional[str] = None


def _new_team_totals():
    return {
        "played": 0,
        "wins": 0,
        "draws": 0,
        "losses": 0,
        "goals_for": 0,
        "goals_against": 0,
        "shots": 0,
        "fouls": 0,
        "yellow_cards": 0,
        "red_cards": 0,
        "substitutions": 0,
    }


def _new_player_totals(player, team, division):
    return {
        "player_id": str(player.id),
        "player_name": player.name,
        "team_id": str(team.id),
        "team_name": team.name,
        "division": division,
        "matches": 0,
        "minutes": 0,
        "goals": 0,
        "assists": 0,
        "rating_total": 0.0,
        "rating_count": 0,
        "yellow_cards": 0,
        "red_cards": 0,
    }


def _metrics_from_totals(totals):
    played = totals["played"]
    denominator = max(played, 1)
    return {
        "played": played,
        "win_percent": round(totals["wins"] * 100 / denominator, 2),
        "draw_percent": round(totals["draws"] * 100 / denominator, 2),
        "loss_percent": round(totals["losses"] * 100 / denominator, 2),
        "avg_goals_for": round(totals["goals_for"] / denominator, 3),
        "avg_goals_against": round(totals["goals_against"] / denominator, 3),
        "avg_shots": round(totals["shots"] / denominator, 3),
        "avg_fouls": round(totals["fouls"] / denominator, 3),
        "avg_yellow_cards": round(totals["yellow_cards"] / denominator, 3),
        "avg_red_cards": round(totals["red_cards"] / denominator, 3),
        "avg_cards": round((totals["yellow_cards"] + totals["red_cards"]) / denominator, 3),
        "avg_substitutions": round(totals["substitutions"] / denominator, 3),
    }


def _division_teams_from_leagues(leagues):
    by_season = defaultdict(dict)
    for league in leagues:
        if league.country != "Brasil" or league.division not in (1, 2):
            continue
        team_ids = list(dict.fromkeys(league.teams or []))
        if len(team_ids) >= 2:
            existing = by_season[league.season].get(league.division)
            if existing is None or len(team_ids) > len(existing):
                by_season[league.season][league.division] = team_ids

    complete_seasons = [
        season for season, divisions in by_season.items()
        if len(divisions.get(1, [])) >= 2 and len(divisions.get(2, [])) >= 2
    ]
    if complete_seasons:
        selected_season = max(complete_seasons, key=str)
        return {
            division: by_season[selected_season][division]
            for division in (1, 2)
        }
    return {}


async def _load_division_teams(world_id: str = "baseline"):
    all_teams = await Team.find(Team.world_id == world_id).to_list()
    result = {}
    for division in (1, 2):
        # Build Lab seasons from baseline clubs. Stored league references can
        # point to IDs from an older data set and are not needed by the Lab.
        teams = [
            team for team in all_teams
            if team.country == "Brasil" and team.division == division
        ]
        if len(teams) < 2:
            raise HTTPException(409, f"Não há times suficientes cadastrados para a Série {'A' if division == 1 else 'B'}.")
        result[division] = teams
    return result


def _copy_team_for_round(team, suspended_until, round_number):
    match_team = team.model_copy(deep=True)
    unavailable = {
        player_id for player_id, until_round in suspended_until.items()
        if until_round >= round_number
    }
    match_team.starter_ids = [pid for pid in (team.starter_ids or []) if pid not in unavailable]
    match_team.bench_ids = [pid for pid in (team.bench_ids or []) if pid not in unavailable]
    while len(match_team.starter_ids) < 11 and match_team.bench_ids:
        match_team.starter_ids.append(match_team.bench_ids.pop(0))
    return match_team


def _record_players(events, player_ratings, teams_by_side, starting_ids_by_side, division, totals):
    players_by_id = _PLAYER_BY_ID.get()
    id_by_name = {}
    minutes_by_side = {}
    started_at_by_side = {}
    for side, team in teams_by_side.items():
        ids = list(dict.fromkeys((team.starter_ids or []) + (team.bench_ids or [])))
        id_by_name[side] = {}
        minutes_by_side[side] = {pid: (90 if pid in starting_ids_by_side[side] else 0) for pid in ids}
        started_at_by_side[side] = {pid: 0 if pid in starting_ids_by_side[side] else None for pid in ids}
        for player_id in ids:
            player = players_by_id.get(player_id)
            if player:
                id_by_name[side][player.name] = player_id

    event_counts = defaultdict(lambda: {"goals": 0, "assists": 0, "yellow_cards": 0, "red_cards": 0})
    for event in events:
        if event.team not in teams_by_side or not event.player_name:
            continue
        player_id = id_by_name[event.team].get(event.player_name)
        if not player_id:
            continue
        stats = event_counts[(event.team, player_id)]
        if event.type == "goal":
            stats["goals"] += 1
        elif event.type == "assist":
            stats["assists"] += 1
        elif event.type == "yellow_card":
            stats["yellow_cards"] += 1
        elif event.type == "red_card":
            stats["red_cards"] += 1
            started_at = started_at_by_side[event.team].get(player_id)
            if started_at is not None:
                minutes_by_side[event.team][player_id] = max(0, event.minute - started_at)
        elif event.type == "substitution":
            minutes_by_side[event.team][player_id] = max(0, 90 - event.minute)
            started_at_by_side[event.team][player_id] = event.minute
            outgoing_name = (event.detail or "").split(";")[0].removeprefix("Saiu: ").strip()
            outgoing_id = id_by_name[event.team].get(outgoing_name)
            if outgoing_id and started_at_by_side[event.team].get(outgoing_id) is not None:
                minutes_by_side[event.team][outgoing_id] = max(0, event.minute - started_at_by_side[event.team][outgoing_id])

    for side, team in teams_by_side.items():
        for player_id, minutes in minutes_by_side[side].items():
            if minutes <= 0:
                continue
            player = players_by_id.get(player_id)
            if not player:
                continue
            key = (division, player_id)
            row = totals.setdefault(key, _new_player_totals(player, team, division))
            row["matches"] += 1
            row["minutes"] += minutes
            event_stats = event_counts[(side, player_id)]
            row["goals"] += event_stats["goals"]
            row["assists"] += event_stats["assists"]
            row["yellow_cards"] += event_stats["yellow_cards"]
            row["red_cards"] += event_stats["red_cards"]
            rating = player_ratings.get(player.name)
            if rating is not None:
                row["rating_total"] += float(rating)
                row["rating_count"] += 1


def _update_discipline(events, teams_by_side, yellow_totals, suspended_until, round_number):
    players_by_id = _PLAYER_BY_ID.get()
    for side, team in teams_by_side.items():
        name_to_id = {}
        roster_ids = list(dict.fromkeys((team.starter_ids or []) + (team.bench_ids or [])))
        for player_id in roster_ids:
            player = players_by_id.get(player_id)
            if player:
                name_to_id[player.name] = player_id
        yellows = defaultdict(int)
        for event in events:
            if event.team != side or not event.player_name:
                continue
            player_id = name_to_id.get(event.player_name)
            if not player_id:
                continue
            if event.type == "red_card":
                ban = 1 if event.detail == "second_yellow" else 2
                suspended_until[player_id] = max(suspended_until.get(player_id, 0), round_number + ban)
            elif event.type == "yellow_card":
                yellows[player_id] += 1
        for player_id, count in yellows.items():
            yellow_totals[player_id] += count
            if yellow_totals[player_id] >= 3:
                yellow_totals[player_id] = 0
                suspended_until[player_id] = max(suspended_until.get(player_id, 0), round_number + 1)


def _count_team_shots(events, side):
    ordered = sorted(events, key=lambda event: event.event_index or 0)
    total = sum(1 for event in ordered if event.team == side and event.type == "shot")

    for index, event in enumerate(ordered):
        if event.team != side:
            continue
        if event.type == "penalty":
            total += 1
            continue
        if event.type not in {"corner", "free_kick"}:
            continue

        # A set piece is a shot attempt only when its resolution emits a save
        # event; some corners are awarded without a resulting attempt.
        for following in ordered[index + 1:]:
            if following.minute != event.minute:
                break
            if following.type in {"shot", "corner", "free_kick", "penalty"}:
                break
            if following.type == "save" and following.team != side:
                total += 1
                break
    return total


def _record_team_match(team, side, score, events, team_totals, standings):
    goals_for = int(score[side])
    other = "away" if side == "home" else "home"
    goals_against = int(score[other])
    row = standings[str(team.id)]
    row["played"] += 1
    row["goals_for"] += goals_for
    row["goals_against"] += goals_against
    if goals_for > goals_against:
        row["points"] += 3
        row["wins"] += 1
    elif goals_for == goals_against:
        row["points"] += 1
        row["draws"] += 1
    else:
        row["losses"] += 1

    totals = team_totals[(str(team.id), side)]
    totals["played"] += 1
    if goals_for > goals_against:
        totals["wins"] += 1
    elif goals_for == goals_against:
        totals["draws"] += 1
    else:
        totals["losses"] += 1
    totals["goals_for"] += goals_for
    totals["goals_against"] += goals_against
    totals["shots"] += _count_team_shots(events, side)
    totals["fouls"] += sum(1 for event in events if event.team == side and event.type == "foul")
    totals["yellow_cards"] += sum(1 for event in events if event.team == side and event.type == "yellow_card")
    totals["red_cards"] += sum(1 for event in events if event.team == side and event.type == "red_card")
    totals["substitutions"] += sum(1 for event in events if event.team == side and event.type == "substitution")


def _enum_value(value):
    return getattr(value, "value", value) if value is not None else None


def _build_summary(
    seasons,
    seed,
    label,
    teams_by_division,
    team_totals,
    division_totals,
    title_counts,
    player_totals,
    coaches_by_team_id,
    style_change_totals,
):
    divisions = []
    team_rows = []
    for division in (1, 2):
        teams = teams_by_division[division]
        general = division_totals[division]
        match_count = max(general["matches"], 1)
        divisions.append({
            "division": "A" if division == 1 else "B",
            "division_number": division,
            "average_per_match": {
                "goals": round(general["goals"] / match_count, 3),
                "shots": round(general["shots"] / match_count, 3),
                "fouls": round(general["fouls"] / match_count, 3),
                "yellow_cards": round(general["yellow_cards"] / match_count, 3),
                "red_cards": round(general["red_cards"] / match_count, 3),
                "cards": round((general["yellow_cards"] + general["red_cards"]) / match_count, 3),
                "substitutions": round(general["substitutions"] / match_count, 3),
            },
            "title_percent_by_team": [
                {
                    "team_id": str(team.id),
                    "team_name": team.name,
                    "titles": title_counts[(division, str(team.id))],
                    "percent": round(title_counts[(division, str(team.id))] * 100 / seasons, 2),
                }
                for team in sorted(teams, key=lambda item: item.name)
            ],
        })
        for team in sorted(teams, key=lambda item: item.name):
            team_id = str(team.id)
            coach = coaches_by_team_id.get(str(team.coach_id)) if team.coach_id else None
            style_stats = style_change_totals[team_id]
            settings = {
                "play_style": _enum_value(getattr(coach, "play_style", None)),
                "play_style_initial": _enum_value(getattr(coach, "play_style", None)),
                "play_style_change_percent": round(
                    style_stats["changed_games"] * 100 / max(style_stats["games"], 1), 2
                ),
                "marking_style": getattr(coach, "marking_style", None),
                "game_management": getattr(coach, "game_management", None),
                "formation": _enum_value(getattr(team, "current_formation", None) or "4-3-3"),
            }
            team_rows.append({
                "team_id": team_id,
                "team_name": team.name,
                "division": "A" if division == 1 else "B",
                **settings,
                "home": _metrics_from_totals(team_totals[(str(team.id), "home")]),
                "away": _metrics_from_totals(team_totals[(str(team.id), "away")]),
            })

    player_rows = []
    for row in player_totals.values():
        player_rows.append({
            "player_id": row["player_id"],
            "player_name": row["player_name"],
            "team_id": row["team_id"],
            "team_name": row["team_name"],
            "division": "A" if row["division"] == 1 else "B",
            "matches": row["matches"],
            "minutes": row["minutes"],
            "goals": row["goals"],
            "assists": row["assists"],
            "average_rating": round(row["rating_total"] / row["rating_count"], 3) if row["rating_count"] else 0.0,
            "yellow_cards": row["yellow_cards"],
            "red_cards": row["red_cards"],
            "cards": row["yellow_cards"] + row["red_cards"],
        })
    player_rows.sort(key=lambda row: (row["division"], row["team_name"], row["player_name"]))
    return {
        "seed": seed,
        "label": label,
        "seasons": seasons,
        "divisions": divisions,
        "teams": team_rows,
        "players": player_rows,
    }


async def _run_simulation(run_id: str):
    run = await SimulationRun.get(run_id)
    if not run:
        return
    cancel_event = _CANCEL_EVENTS.get(run_id)
    if run.cancel_requested or (cancel_event and cancel_event.is_set()):
        run.status = "cancelled"
        run.completed_at = datetime.utcnow()
        await run.replace()
        _CANCEL_EVENTS.pop(run_id, None)
        return
    run.status = "running"
    run.started_at = datetime.utcnow()
    run.progress = {**run.progress, "percent": 0.0}
    await run.replace()

    player_cache_token = None
    try:
        divisions = await _load_division_teams(_LAB_SOURCE_WORLD)
        teams_by_id = {str(team.id): team for teams in divisions.values() for team in teams}
        all_players = await Player.find(Player.world_id == _LAB_SOURCE_WORLD).to_list()
        players_by_id = {str(player.id): player for player in all_players}
        player_cache_token = _PLAYER_BY_ID.set(players_by_id)
        coaches_by_team_id = {
            str(coach.id): coach
            for coach in await Coach.find(Coach.world_id == _LAB_SOURCE_WORLD).to_list()
        }

        team_totals = defaultdict(_new_team_totals)
        division_totals = {
            division: {"matches": 0, "goals": 0, "shots": 0, "fouls": 0, "yellow_cards": 0, "red_cards": 0, "substitutions": 0}
            for division in (1, 2)
        }
        title_counts = defaultdict(int)
        player_totals = {}
        style_change_totals = defaultdict(lambda: {"games": 0, "changed_games": 0})
        seasons = run.seasons_requested
        seed = run.seed
        rounds_by_division = {
            division: generate_calendar(
                [str(team.id) for team in teams],
                datetime(2026, 4, 1),
            )
            for division, teams in divisions.items()
        }
        total_matches = seasons * sum(
            sum(len(round_item.matches) for round_item in rounds)
            for rounds in rounds_by_division.values()
        )
        completed_matches = 0
        run.progress = {
            "percent": 0.0,
            "completed_matches": 0,
            "total_matches": total_matches,
            "current_season": 0,
            "current_division": None,
            "current_round": 0,
        }
        await run.replace()

        for season_index in range(seasons):
            season_number = season_index + 1
            with seeded_simulation((seed + season_index) % (2**63)):
                for division in (1, 2):
                    base_teams = divisions[division]
                    division_name = "A" if division == 1 else "B"
                    standings = {
                        str(team.id): {
                            "points": 0, "wins": 0, "draws": 0, "losses": 0,
                            "goals_for": 0, "goals_against": 0, "played": 0,
                        }
                        for team in base_teams
                    }
                    yellow_totals = defaultdict(int)
                    suspended_until = {}
                    rounds = rounds_by_division[division]

                    for round_item in rounds:
                        if round_item.round_number == 20:
                            yellow_totals.clear()
                        for league_match in round_item.matches:
                            if run.cancel_requested or (cancel_event and cancel_event.is_set()):
                                run.status = "cancelled"
                                run.cancel_requested = True
                                run.progress = {
                                    **run.progress,
                                    "completed_matches": completed_matches,
                                    "percent": round(completed_matches * 100 / max(total_matches, 1), 2),
                                }
                                run.completed_at = datetime.utcnow()
                                await run.replace()
                                return
                            home_template = teams_by_id[league_match.home_team_id]
                            away_template = teams_by_id[league_match.away_team_id]
                            home = _copy_team_for_round(home_template, suspended_until, round_item.round_number)
                            away = _copy_team_for_round(away_template, suspended_until, round_item.round_number)
                            home = await apply_cpu_lineup_rotation(home, persist=False, player_cache=players_by_id)
                            away = await apply_cpu_lineup_rotation(away, persist=False, player_cache=players_by_id)
                            starting_ids = {
                                "home": list(home.starter_ids),
                                "away": list(away.starter_ids),
                            }
                            match_instructions = {
                                "_simulation_lab": True,
                                "_lab_context": {
                                    "players_by_id": players_by_id,
                                    "coaches_by_team_id": coaches_by_team_id,
                                },
                            }
                            events, score, _analysis, player_ratings, _stamina, _passes, _opp_state = await simulate_match(
                                home,
                                away,
                                match_instructions,
                            )
                            team_by_side = {"home": home, "away": away}
                            style_changed_sides = {
                                event.team for event in events
                                if event.type == "tactical_adjustment"
                                and event.detail
                                and "Estilo:" in event.detail
                            }
                            _record_team_match(home, "home", score, events, team_totals, standings)
                            _record_team_match(away, "away", score, events, team_totals, standings)
                            for side, team in team_by_side.items():
                                style_stats = style_change_totals[str(team.id)]
                                style_stats["games"] += 1
                                style_stats["changed_games"] += side in style_changed_sides
                            _record_players(events, player_ratings, team_by_side, starting_ids, division, player_totals)
                            _update_discipline(events, team_by_side, yellow_totals, suspended_until, round_item.round_number)

                            general = division_totals[division]
                            general["matches"] += 1
                            general["goals"] += int(score["home"]) + int(score["away"])
                            general["shots"] += _count_team_shots(events, "home") + _count_team_shots(events, "away")
                            for event_type, key in (
                                ("foul", "fouls"),
                                ("yellow_card", "yellow_cards"), ("red_card", "red_cards"),
                                ("substitution", "substitutions"),
                            ):
                                general[key] += sum(1 for event in events if event.type == event_type)
                            completed_matches += 1
                            await asyncio.sleep(0)
                            if cancel_event and cancel_event.is_set():
                                run.cancel_requested = True
                                run.status = "cancelled"
                                run.progress = {
                                    **run.progress,
                                    "completed_matches": completed_matches,
                                    "percent": round(completed_matches * 100 / max(total_matches, 1), 2),
                                }
                                run.completed_at = datetime.utcnow()
                                await run.replace()
                                return

                        run.progress = {
                            "percent": round(completed_matches * 100 / max(total_matches, 1), 2),
                            "completed_matches": completed_matches,
                            "total_matches": total_matches,
                            "current_season": season_number,
                            "current_division": division_name,
                            "current_round": round_item.round_number,
                        }
                        await run.replace()
                        if cancel_event and cancel_event.is_set():
                            run.cancel_requested = True
                            run.status = "cancelled"
                            run.completed_at = datetime.utcnow()
                            await run.replace()
                            return

                    champion_id = min(
                        standings,
                        key=lambda team_id: (
                            -standings[team_id]["points"],
                            -(standings[team_id]["goals_for"] - standings[team_id]["goals_against"]),
                            -standings[team_id]["goals_for"],
                            teams_by_id[team_id].name,
                        ),
                    )
                    title_counts[(division, champion_id)] += 1

            run.seasons_completed = season_number
            run.progress = {
                **run.progress,
                "current_season": season_number,
                "current_division": None,
                "current_round": 0,
            }
            await run.replace()
            if cancel_event and cancel_event.is_set():
                run.cancel_requested = True
                run.status = "cancelled"
                run.completed_at = datetime.utcnow()
                await run.replace()
                return

        if run.cancel_requested or (cancel_event and cancel_event.is_set()):
            run.status = "cancelled"
            run.completed_at = datetime.utcnow()
            await run.replace()
            return
        run.summary = _build_summary(
            seasons,
            seed,
            run.label,
            divisions,
            team_totals,
            division_totals,
            title_counts,
            player_totals,
            coaches_by_team_id,
            style_change_totals,
        )
        run.status = "completed"
        run.progress = {**run.progress, "percent": 100.0}
        run.completed_at = datetime.utcnow()
        await run.replace()
    except Exception as exc:
        run.status = "failed"
        run.error = str(exc)[:1000]
        run.completed_at = datetime.utcnow()
        await run.replace()
    finally:
        if player_cache_token is not None:
            _PLAYER_BY_ID.reset(player_cache_token)
        _CANCEL_EVENTS.pop(run_id, None)


async def _resolve_source_world_id() -> str:
    save = await GameSave.find_all().sort("-updated_at").first_or_none()
    return save.world_id if save else "legacy"


async def _load_europe_leagues(world_id: str):
    leagues = await League.find(
        League.world_id == world_id, League.division == 1
    ).to_list()
    leagues_by_country = {l.country: l for l in leagues if l.country in EUROPE_COUNTRIES}
    missing = [c for c in EUROPE_COUNTRIES if c not in leagues_by_country]
    if missing:
        raise HTTPException(
            409,
            f"Faltam ligas criadas para: {', '.join(missing)}. "
            "Crie a liga de 10 times desses países antes de simular.",
        )

    all_team_ids = set()
    for league in leagues_by_country.values():
        all_team_ids.update(league.teams)

    all_teams = await Team.find(Team.world_id == world_id).to_list()
    teams_by_id = {str(t.id): t for t in all_teams if str(t.id) in all_team_ids}
    for country, league in leagues_by_country.items():
        if len(league.teams) < 2:
            raise HTTPException(409, f"A liga de {country} não tem times suficientes.")

    all_players = await Player.find(Player.world_id == world_id).to_list()
    players_by_id = {str(p.id): p for p in all_players}
    coaches_by_team_id = {
        str(c.id): c for c in await Coach.find(Coach.world_id == world_id).to_list()
    }
    return leagues_by_country, teams_by_id, players_by_id, coaches_by_team_id


async def _play_round_robin(
    group_key: str,
    team_ids: list[str],
    rounds,
    teams_by_id: dict,
    players_by_id: dict,
    run: SimulationRun,
    cancel_event,
    group_totals: dict,
    completed_counter: list,
    total_matches: int,
):
    """Roda um returno completo e devolve a classificação final (standings)."""
    standings = {
        team_id: {
            "points": 0, "wins": 0, "draws": 0, "losses": 0,
            "goals_for": 0, "goals_against": 0, "played": 0,
        }
        for team_id in team_ids
    }
    yellow_totals = defaultdict(int)
    suspended_until = {}

    for round_item in rounds:
        if round_item.round_number == 20:
            yellow_totals.clear()
        for league_match in round_item.matches:
            if run.cancel_requested or (cancel_event and cancel_event.is_set()):
                raise asyncio.CancelledError()
            home_template = teams_by_id[league_match.home_team_id]
            away_template = teams_by_id[league_match.away_team_id]
            home = _copy_team_for_round(home_template, suspended_until, round_item.round_number)
            away = _copy_team_for_round(away_template, suspended_until, round_item.round_number)
            home = await apply_cpu_lineup_rotation(home, persist=False, player_cache=players_by_id)
            away = await apply_cpu_lineup_rotation(away, persist=False, player_cache=players_by_id)
            match_instructions = {"_simulation_lab": True, "_lab_context": {}}
            events, score, _analysis, _ratings, _stamina, _passes, _opp_state = await simulate_match(
                home, away, match_instructions,
            )
            _record_team_match(home, "home", score, events, group_totals, standings)
            _record_team_match(away, "away", score, events, group_totals, standings)
            _update_discipline(events, {"home": home, "away": away}, yellow_totals, suspended_until, round_item.round_number)
            completed_counter[0] += 1
            run.progress = {
                "percent": round(completed_counter[0] * 100 / max(total_matches, 1), 2),
                "completed_matches": completed_counter[0],
                "total_matches": total_matches,
                "current_season": run.progress.get("current_season", 0),
                "current_division": group_key,
                "current_round": round_item.round_number,
            }
            await run.replace()
            await asyncio.sleep(0)
    return standings


def _ranked_standings(standings: dict, teams_by_id: dict) -> list[str]:
    return sorted(
        standings.keys(),
        key=lambda team_id: (
            -standings[team_id]["points"],
            -(standings[team_id]["goals_for"] - standings[team_id]["goals_against"]),
            -standings[team_id]["goals_for"],
            teams_by_id[team_id].name,
        ),
    )


async def _run_europe_simulation(run_id: str):
    run = await SimulationRun.get(run_id)
    if not run:
        return
    cancel_event = _CANCEL_EVENTS.get(run_id)
    run.status = "running"
    run.started_at = datetime.utcnow()
    await run.replace()

    player_cache_token = None
    try:
        world_id = await _resolve_source_world_id()
        leagues_by_country, teams_by_id, players_by_id, coaches_by_team_id = await _load_europe_leagues(world_id)
        player_cache_token = _PLAYER_BY_ID.set(players_by_id)

        rounds_by_country = {
            country: generate_calendar(league.teams, datetime(2026, 8, 1))
            for country, league in leagues_by_country.items()
        }
        matches_per_season = sum(
            sum(len(r.matches) for r in rounds) for rounds in rounds_by_country.values()
        )
        cl_team_count = EUROPE_CL_SLOTS_PER_LEAGUE * len(EUROPE_COUNTRIES)
        cl_matches_per_season = cl_team_count * (cl_team_count - 1)  # turno e returno
        total_matches = run.seasons_requested * (matches_per_season + cl_matches_per_season)
        completed = [0]

        group_totals = defaultdict(_new_team_totals)
        league_title_counts = defaultdict(int)
        cl_title_counts = defaultdict(int)
        run.progress = {"percent": 0.0, "completed_matches": 0, "total_matches": total_matches,
                        "current_season": 0, "current_division": None, "current_round": 0}
        await run.replace()

        for season_index in range(run.seasons_requested):
            season_number = season_index + 1
            run.progress = {**run.progress, "current_season": season_number}
            with seeded_simulation((run.seed + season_index) % (2**63)):
                cl_qualifiers = []
                league_standings_this_season = {}
                for country, league in leagues_by_country.items():
                    standings = await _play_round_robin(
                        f"{country}", league.teams, rounds_by_country[country],
                        teams_by_id, players_by_id, run, cancel_event,
                        group_totals, completed, total_matches,
                    )
                    ranking = _ranked_standings(standings, teams_by_id)
                    league_title_counts[(country, ranking[0])] += 1
                    cl_qualifiers.extend(ranking[:EUROPE_CL_SLOTS_PER_LEAGUE])
                    league_standings_this_season[country] = {
                        "ranking": ranking, "standings": standings,
                    }

                cl_rounds = generate_calendar(cl_qualifiers, datetime(2027, 1, 1))
                cl_standings = await _play_round_robin(
                    "Champions League", cl_qualifiers, cl_rounds,
                    teams_by_id, players_by_id, run, cancel_event,
                    group_totals, completed, total_matches,
                )
                cl_ranking = _ranked_standings(cl_standings, teams_by_id)
                cl_title_counts[cl_ranking[0]] += 1

            run.seasons_completed = season_number
            await run.replace()

        leagues_summary = []
        for country, league in leagues_by_country.items():
            team_rows = []
            for team_id in league.teams:
                team = teams_by_id[team_id]
                coach = coaches_by_team_id.get(str(team.coach_id)) if team.coach_id else None
                team_rows.append({
                    "team_id": team_id,
                    "team_name": team.name,
                    "coach_name": getattr(coach, "name", None),
                    "titles": league_title_counts[(country, team_id)],
                    "title_percent": round(league_title_counts[(country, team_id)] * 100 / run.seasons_requested, 2),
                    "home": _metrics_from_totals(group_totals[(team_id, "home")]),
                    "away": _metrics_from_totals(group_totals[(team_id, "away")]),
                })
            team_rows.sort(key=lambda r: -r["titles"])
            leagues_summary.append({"country": country, "league_name": league.name, "teams": team_rows})

        cl_rows = sorted(
            [
                {
                    "team_id": team_id,
                    "team_name": teams_by_id[team_id].name,
                    "country": teams_by_id[team_id].country,
                    "titles": cl_title_counts[team_id],
                    "title_percent": round(cl_title_counts[team_id] * 100 / run.seasons_requested, 2),
                }
                for team_id in {tid for q in [lg.teams for lg in leagues_by_country.values()] for tid in q}
                if cl_title_counts[team_id] > 0
            ],
            key=lambda r: -r["titles"],
        )

        run.summary = {
            "seed": run.seed,
            "label": run.label,
            "seasons": run.seasons_requested,
            "source_world_id": world_id,
            "leagues": leagues_summary,
            "champions_league": {
                "slots_per_league": EUROPE_CL_SLOTS_PER_LEAGUE,
                "champions": cl_rows,
            },
        }
        run.status = "completed"
        run.progress = {**run.progress, "percent": 100.0}
        run.completed_at = datetime.utcnow()
        await run.replace()
    except asyncio.CancelledError:
        run.status = "cancelled"
        run.completed_at = datetime.utcnow()
        await run.replace()
    except Exception as exc:
        run.status = "failed"
        run.error = str(exc)[:1000]
        run.completed_at = datetime.utcnow()
        await run.replace()
    finally:
        if player_cache_token is not None:
            _PLAYER_BY_ID.reset(player_cache_token)
        _CANCEL_EVENTS.pop(run_id, None)


def _serialize_run(run: SimulationRun, include_summary: bool = False):
    result = {
        "id": str(run.id),
        "mode": run.mode,
        "label": run.label,
        "seed": run.seed,
        "seasons_requested": run.seasons_requested,
        "seasons_completed": run.seasons_completed,
        "status": run.status,
        "progress": run.progress,
        "error": run.error,
        "created_at": run.created_at,
        "started_at": run.started_at,
        "completed_at": run.completed_at,
    }
    if include_summary:
        result["summary"] = run.summary
    return result


@router.post("/simulate", status_code=202)
async def start_simulation(request: LabSimulationRequest, background_tasks: BackgroundTasks):
    seed = request.seed if request.seed is not None else secrets.randbits(32)
    run = SimulationRun(
        world_id="lab",
        label=request.label,
        seed=seed,
        seasons_requested=request.seasons,
        status="queued",
    )
    await run.insert()
    _CANCEL_EVENTS[str(run.id)] = asyncio.Event()
    background_tasks.add_task(_run_simulation, str(run.id))
    return _serialize_run(run)


@router.post("/simulate-europe", status_code=202)
async def start_europe_simulation(request: LabSimulationRequest, background_tasks: BackgroundTasks):
    seed = request.seed if request.seed is not None else secrets.randbits(32)
    run = SimulationRun(
        world_id="lab_europe",
        mode="europe",
        label=request.label,
        seed=seed,
        seasons_requested=request.seasons,
        status="queued",
    )
    await run.insert()
    _CANCEL_EVENTS[str(run.id)] = asyncio.Event()
    background_tasks.add_task(_run_europe_simulation, str(run.id))
    return _serialize_run(run)


@router.post("/career", status_code=202)
async def start_career(request: LabSimulationRequest, background_tasks: BackgroundTasks):
    seed = request.seed if request.seed is not None else secrets.randbits(32)
    run = SimulationRun(
        world_id="lab",
        mode="career",
        label=request.label,
        seed=seed,
        seasons_requested=request.seasons,
        status="queued",
    )
    await run.insert()
    _CANCEL_EVENTS[str(run.id)] = asyncio.Event()

    from services.career_lab_service import run_career
    background_tasks.add_task(_run_career_task, run_career, str(run.id), _CANCEL_EVENTS[str(run.id)])
    return _serialize_run(run)


async def _run_career_task(run_career, run_id: str, cancel_event: asyncio.Event):
    try:
        await run_career(run_id, cancel_event)
    finally:
        _CANCEL_EVENTS.pop(run_id, None)


@router.post("/runs/{run_id}/cancel")
async def cancel_simulation_run(run_id: str):
    try:
        run = await SimulationRun.get(run_id)
        if run and run.world_id not in _RUN_WORLD_IDS:
            run = None
    except Exception:
        run = None
    if not run:
        raise HTTPException(404, "Execução de laboratório não encontrada.")
    if run.status in {"completed", "failed", "cancelled"}:
        return _serialize_run(run)

    cancel_event = _CANCEL_EVENTS.get(run_id)
    if cancel_event:
        cancel_event.set()
    run.cancel_requested = True
    run.status = "cancelled"
    run.completed_at = datetime.utcnow()
    await run.replace()
    return _serialize_run(run)


@router.get("/runs")
async def list_simulation_runs():
    runs = await SimulationRun.find({"world_id": {"$in": list(_RUN_WORLD_IDS)}}).sort("-created_at").limit(100).to_list()
    return [_serialize_run(run) for run in runs]


@router.get("/runs/{run_id}")
async def get_simulation_run(run_id: str):
    try:
        run = await SimulationRun.get(run_id)
        if run and run.world_id not in _RUN_WORLD_IDS:
            run = None
    except Exception:
        run = None
    if not run:
        raise HTTPException(404, "Execução de laboratório não encontrada.")
    return _serialize_run(run, include_summary=True)
