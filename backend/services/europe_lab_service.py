"""Simulação das 5 principais ligas europeias + Champions League, isolada do
Campeonato Brasileiro. Lê os times/jogadores/ligas de um mundo já existente
(nunca grava neles) e devolve resultados em memória: classificação, calendário
rodada a rodada e artilheiros — usado tanto pelo Laboratório (modo Simulação)
quanto pelo modo Carreira.
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import datetime

from engine.simulation import simulate_match
from models.coach import Coach
from models.game_save import GameSave
from models.league import League
from models.player import Player
from models.team import Team
from routes.league_route import apply_cpu_lineup_rotation
from services.league_service import generate_calendar

EUROPE_COUNTRIES = ["Inglaterra", "Alemanha", "Itália", "Espanha", "França"]
EUROPE_CL_SLOTS_PER_LEAGUE = 4
EUROPE_CL_GROUP_COUNT = 4


async def resolve_source_world_id() -> str:
    # "Novo Save" é o rótulo fixo que create_world_from_baseline() usa para o
    # mundo descartável de uma rodada de Carreira; nunca é o save real do
    # jogador, então nunca deve ser escolhido aqui mesmo que fique órfão.
    save = await GameSave.find(GameSave.save_name != "Novo Save").sort("-updated_at").first_or_none()
    if not save:
        save = await GameSave.find_all().sort("-updated_at").first_or_none()
    return save.world_id if save else "legacy"


async def load_europe_leagues(world_id: str):
    leagues = await League.find(
        League.world_id == world_id, League.division == 1
    ).to_list()
    leagues_by_country: dict = {}
    for l in leagues:
        if l.country not in EUROPE_COUNTRIES:
            continue
        current = leagues_by_country.get(l.country)
        if current is None or len(l.teams) > len(current.teams):
            leagues_by_country[l.country] = l
    missing = [c for c in EUROPE_COUNTRIES if c not in leagues_by_country]
    if missing:
        raise RuntimeError(
            f"Faltam ligas criadas para: {', '.join(missing)}. "
            "Crie a liga de 10 times desses países antes de simular."
        )

    all_team_ids = set()
    for league in leagues_by_country.values():
        if len(league.teams) < 2:
            raise RuntimeError(f"A liga de {league.country} não tem times suficientes.")
        all_team_ids.update(league.teams)

    all_teams = await Team.find(Team.world_id == world_id).to_list()
    teams_by_id = {str(t.id): t for t in all_teams if str(t.id) in all_team_ids}
    all_players = await Player.find(Player.world_id == world_id).to_list()
    players_by_id = {str(p.id): p for p in all_players}
    coaches_by_team_id = {
        str(c.id): c for c in await Coach.find(Coach.world_id == world_id).to_list()
    }
    return leagues_by_country, teams_by_id, players_by_id, coaches_by_team_id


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


def _update_discipline(events, teams_by_side, players_by_id, yellow_totals, suspended_until, round_number):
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


def _record_scorers(events, teams_by_side, players_by_id, scorers: dict):
    for side, team in teams_by_side.items():
        name_to_id = {}
        roster_ids = list(dict.fromkeys((team.starter_ids or []) + (team.bench_ids or [])))
        for player_id in roster_ids:
            player = players_by_id.get(player_id)
            if player:
                name_to_id[player.name] = player_id
        for event in events:
            if event.team != side or event.type != "goal" or not event.player_name:
                continue
            player_id = name_to_id.get(event.player_name)
            if not player_id:
                continue
            row = scorers.setdefault(player_id, {
                "player_id": player_id,
                "player_name": players_by_id[player_id].name,
                "team_id": str(team.id),
                "team_name": team.name,
                "goals": 0,
            })
            row["goals"] += 1


async def _play_round_robin(
    group_key: str,
    team_ids: list[str],
    rounds,
    teams_by_id: dict,
    players_by_id: dict,
    scorers: dict,
    progress_cb=None,
    on_round_end=None,
):
    standings = {
        team_id: {
            "points": 0, "wins": 0, "draws": 0, "losses": 0,
            "goals_for": 0, "goals_against": 0, "played": 0,
        }
        for team_id in team_ids
    }
    yellow_totals = defaultdict(int)
    suspended_until = {}
    calendar = []

    for round_item in rounds:
        if round_item.round_number == 20:
            yellow_totals.clear()
        for league_match in round_item.matches:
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
            team_by_side = {"home": home, "away": away}
            for side, team in team_by_side.items():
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
            _update_discipline(events, team_by_side, players_by_id, yellow_totals, suspended_until, round_item.round_number)
            _record_scorers(events, team_by_side, players_by_id, scorers)
            calendar.append({
                "round": round_item.round_number,
                "home_team_id": str(home.id),
                "home_team_name": home.name,
                "away_team_id": str(away.id),
                "away_team_name": away.name,
                "home_score": int(score["home"]),
                "away_score": int(score["away"]),
            })
            if progress_cb:
                await progress_cb()
            await asyncio.sleep(0)
        if on_round_end:
            await on_round_end(round_item.round_number)
    return standings, calendar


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


def _assign_champions_groups(cl_qualifiers_by_country: dict) -> dict:
    """Distribui o top 4 de cada uma das 5 ligas em 4 grupos de 5, garantindo
    um time de cada país por grupo (critério simples, sem sorteio real de
    potes — suficiente para validar o motor)."""
    groups = {f"Grupo {letter}": [] for letter in "ABCD"}
    group_names = list(groups.keys())
    for country, ranking in cl_qualifiers_by_country.items():
        for index, team_id in enumerate(ranking[:EUROPE_CL_SLOTS_PER_LEAGUE]):
            groups[group_names[index % len(group_names)]].append(team_id)
    return groups


async def simulate_europe_season(world_id: str, seed: int, season_label: str, progress_cb=None, market_cb=None):
    """market_cb(country, round_number), when given, is awaited once per round of each
    country's domestic league (not during the Champions League groups, which have no
    domestic market of their own) — this is what lets CPU transfers happen round by
    round, the same cadence the Brasileirao already uses, instead of a single batch."""
    leagues_by_country, teams_by_id, players_by_id, _coaches_by_team_id = await load_europe_leagues(world_id)

    leagues_result = {}
    cl_qualifiers_by_country = {}

    for country, league in leagues_by_country.items():
        league_scorers: dict = {}
        rounds = generate_calendar(league.teams, datetime(2026, 8, 1))
        on_round_end = (lambda round_number, c=country: market_cb(c, round_number)) if market_cb else None
        standings, calendar = await _play_round_robin(
            country, league.teams, rounds, teams_by_id, players_by_id, league_scorers, progress_cb, on_round_end,
        )
        ranking = _ranked_standings(standings, teams_by_id)
        cl_qualifiers_by_country[country] = ranking
        leagues_result[country] = {
            "league_name": league.name,
            "champion_team_id": ranking[0],
            "champion_team_name": teams_by_id[ranking[0]].name,
            "top_scorers": sorted(league_scorers.values(), key=lambda row: -row["goals"])[:10],
            "standings": [
                {
                    "team_id": team_id,
                    "team_name": teams_by_id[team_id].name,
                    "position": position + 1,
                    **standings[team_id],
                    "goal_difference": standings[team_id]["goals_for"] - standings[team_id]["goals_against"],
                }
                for position, team_id in enumerate(ranking)
            ],
            "calendar": calendar,
        }

    groups = _assign_champions_groups(cl_qualifiers_by_country)
    groups_result = {}
    group_winners = []
    cl_scorers: dict = {}
    for group_name, team_ids in groups.items():
        rounds = generate_calendar(team_ids, datetime(2027, 1, 1))
        standings, calendar = await _play_round_robin(
            group_name, team_ids, rounds, teams_by_id, players_by_id, cl_scorers, progress_cb,
        )
        ranking = _ranked_standings(standings, teams_by_id)
        group_winners.append(ranking[0])
        groups_result[group_name] = {
            "standings": [
                {
                    "team_id": team_id,
                    "team_name": teams_by_id[team_id].name,
                    "country": teams_by_id[team_id].country,
                    "position": position + 1,
                    **standings[team_id],
                    "goal_difference": standings[team_id]["goals_for"] - standings[team_id]["goals_against"],
                }
                for position, team_id in enumerate(ranking)
            ],
            "calendar": calendar,
        }

    cl_champion_id = max(
        group_winners,
        key=lambda team_id: next(
            row["points"] for group in groups_result.values() for row in group["standings"]
            if row["team_id"] == team_id
        ),
    )

    top_scorers = sorted(cl_scorers.values(), key=lambda row: -row["goals"])[:20]

    return {
        "season_label": season_label,
        "leagues": leagues_result,
        "champions_league": {
            "slots_per_league": EUROPE_CL_SLOTS_PER_LEAGUE,
            "groups": groups_result,
            "champion_team_id": cl_champion_id,
            "champion_team_name": teams_by_id[cl_champion_id].name,
            "top_scorers": top_scorers,
        },
    }
