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
from models.league import League
from models.player import Player
from models.simulation_run import SimulationRun
from models.team import Team
from routes.league_route import apply_cpu_lineup_rotation
from services.league_service import generate_calendar

router = APIRouter(prefix="/lab", tags=["simulation-lab"])
_PLAYER_BY_ID: ContextVar[dict] = ContextVar("lab_player_cache", default={})
_CANCEL_EVENTS: dict[str, asyncio.Event] = {}
_RUN_WORLD_IDS = ("lab", "baseline")  # baseline rows are historical lab runs
_LAB_SOURCE_WORLD = "baseline"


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
