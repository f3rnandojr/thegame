from __future__ import annotations

import asyncio
from datetime import datetime

from engine.simulation import seeded_simulation
from models.coach import Coach
from models.coach_history import CoachHistory
from models.game_save import GameSave
from models.league import League
from models.player import Player
from models.sponsorship import Sponsorship
from models.standings import Standings
from models.team import Team
from models.transfer_proposal import TransferProposal
from models.youth_academy import YouthAcademy
from routes.league_route import simulate_league_round_matches
from routes.season_route import SeasonTransitionRequest, final_table, transition_season
from services.europe_lab_service import EUROPE_COUNTRIES, resolve_source_world_id, simulate_europe_season
from services.manager_service import fill_coach_vacancies
from services.transfer_service import TransferService
from services.world_service import create_world_from_baseline
from services.world_scope import get_in_world


async def _cleanup_world(world_id: str) -> None:
    # Delete only records belonging to the temporary world created for this run.
    from models.game_state import GameState
    from models.match import Match
    from models.notification import Notification
    from models.opponent_state import OpponentState
    from models.player_stats import PlayerStats
    from models.sponsor import Sponsor
    from models.staff import Staff
    from models.stadium import Stadium
    from models.training_team import TrainingTeam
    from models.transaction import Transaction
    from models.user_team import UserTeam

    models = (
        GameSave, Team, Player, Coach, Stadium, League, Standings, GameState,
        Match, PlayerStats, OpponentState, Notification, TransferProposal,
        Sponsorship, Sponsor, YouthAcademy, Staff, TrainingTeam, Transaction,
        CoachHistory, UserTeam,
    )
    for model in models:
        await model.get_pymongo_collection().delete_many({"world_id": world_id})


async def _team_index(world_id: str) -> dict[str, Team]:
    return {str(team.id): team for team in await Team.find(Team.world_id == world_id).to_list()}


def _coach_change_row(change: CoachHistory) -> dict:
    return {
        "team_id": change.team_id,
        "team_name": change.team_name,
        "previous_coach_id": change.previous_coach_id,
        "previous_coach_name": change.previous_coach_name,
        "new_coach_id": change.new_coach_id,
        "new_coach_name": change.new_coach_name,
        "reason": change.reason,
        "round": change.round_number,
    }


async def _record_market_moves(proposals: list[TransferProposal], teams: dict[str, Team]) -> list[dict]:
    moves = []
    for proposal in proposals:
        if proposal.status != "accepted":
            continue
        player = await get_in_world(Player, proposal.player_id, proposal.world_id)
        source = teams.get(str(proposal.from_team_id)) if proposal.from_team_id else None
        destination = teams.get(str(proposal.to_team_id)) if proposal.to_team_id else None
        details = proposal.offer_details or {}
        moves.append({
            "player_id": proposal.player_id,
            "player_name": player.name if player else "Jogador",
            "from_team_id": str(source.id) if source else None,
            "from_team_name": source.name if source else "Agente livre",
            "to_team_id": str(destination.id) if destination else None,
            "to_team_name": destination.name if destination else "Agente livre",
            "type": proposal.offer_type,
            "value": int(
                details.get("offered_value")
                or (player.signing_bonus_total if proposal.offer_type == "free_agent" and player else 0)
                or 0
            ),
        })
    return moves


async def run_career(run_id: str, cancel_event: asyncio.Event | None = None) -> None:
    from models.simulation_run import SimulationRun

    run = await SimulationRun.get(run_id)
    if not run:
        return
    world_id: str | None = None
    run.status = "running"
    run.started_at = datetime.utcnow()
    run.progress = {**run.progress, "percent": 0.0}
    await run.replace()

    try:
        europe_source_world_id = await resolve_source_world_id()
        save, _ = await create_world_from_baseline()
        world_id = save.world_id
        annual_reports = []
        current_year = 2026
        initial_leagues = await League.find(
            League.world_id == world_id,
            League.country == "Brasil",
            {"division": {"$in": [1, 2]}},
        ).to_list()
        if not initial_leagues:
            raise RuntimeError("O baseline não criou ligas brasileiras das Séries A e B.")

        total_matches = run.seasons_requested * sum(
            len(round_item.matches) for league in initial_leagues for round_item in league.rounds
        )
        completed_matches = 0

        for year_index in range(run.seasons_requested):
            if run.cancel_requested or (cancel_event and cancel_event.is_set()):
                run.status = "cancelled"
                break

            year = current_year + year_index
            season = str(year)
            leagues = await League.find(
                League.world_id == world_id,
                League.country == "Brasil",
                League.season == season,
                {"division": {"$in": [1, 2]}},
            ).to_list()
            leagues.sort(key=lambda item: item.division)
            if len(leagues) != 2:
                raise RuntimeError(f"Esperava as Séries A e B em {season}; encontrei {len(leagues)} liga(s).")

            teams = await _team_index(world_id)
            divisions_at_start = {team_id: team.division for team_id, team in teams.items()}
            # Reconcile any baseline vacancy with the same prestige-ordered rules.
            await fill_coach_vacancies(world_id, season)

            match_count = sum(len(round_item.matches) for league in leagues for round_item in league.rounds)
            round_count = max(len(league.rounds) for league in leagues)
            year_moves: list[dict] = []
            with seeded_simulation((int(run.seed) + year_index) % (2**63)):
                for round_number in range(1, round_count + 1):
                    if run.cancel_requested or (cancel_event and cancel_event.is_set()):
                        run.status = "cancelled"
                        break
                    for league in leagues:
                        await simulate_league_round_matches(
                            league, round_number, user_team_id=None, skip_user_match=False
                        )
                    # Run the game's CPU market and its normal proposal resolution.
                    current_day = year_index * 365 + round_number * 7
                    await TransferService.generate_cpu_market_activity(current_day, world_id=world_id)
                    resolved = await TransferService.resolve_pending_proposals(current_day + 7, world_id=world_id)
                    teams = await _team_index(world_id)
                    year_moves.extend(await _record_market_moves(resolved, teams))

                    completed_matches += sum(
                        len(round_item.matches) for league in leagues
                        for round_item in league.rounds if round_item.round_number == round_number
                    )
                    run.progress = {
                        "percent": round(completed_matches * 100 / max(total_matches, 1), 2),
                        "completed_matches": completed_matches,
                        "total_matches": total_matches,
                        "current_season": year_index + 1,
                        "current_division": "A/B",
                        "current_round": round_number,
                    }
                    await run.replace()

            if run.status == "cancelled":
                break

            champions = []
            positions: dict[str, int] = {}
            for league in leagues:
                table = await final_table(str(league.id), world_id)
                if table:
                    winner = teams.get(str(table[0].team_id))
                    coach = await get_in_world(Coach, winner.coach_id, world_id) if winner and winner.coach_id else None
                    series = "A" if league.division == 1 else "B"
                    champions.append({
                        "series": series,
                        "team_id": table[0].team_id,
                        "team_name": table[0].team_name,
                        "coach_id": str(coach.id) if coach else None,
                        "coach_name": coach.name if coach else None,
                    })
                    positions.update({row.team_id: index + 1 for index, row in enumerate(table)})

            europe_report = None
            try:
                run.progress = {**run.progress, "current_division": "Europa"}
                await run.replace()
                from models.game_state import GameState as _GameState
                europe_state = await _GameState.find_one(_GameState.world_id == europe_source_world_id)
                europe_day_box = {"day": europe_state.current_day if europe_state else 1}
                europe_moves: list[dict] = []

                async def europe_market_tick(country: str, round_number: int) -> None:
                    europe_day_box["day"] += 7
                    day = europe_day_box["day"]
                    await TransferService.generate_cpu_market_activity(
                        day, world_id=europe_source_world_id, country=country,
                    )
                    resolved = await TransferService.resolve_pending_proposals(
                        day + 7, world_id=europe_source_world_id,
                    )
                    europe_teams_now = await _team_index(europe_source_world_id)
                    europe_moves.extend(await _record_market_moves(resolved, europe_teams_now))
                    run.progress = {**run.progress, "current_division": "Europa", "current_round": round_number}
                    await run.replace()

                europe_report = await simulate_europe_season(
                    europe_source_world_id, int(run.seed) + year_index, season,
                    market_cb=europe_market_tick,
                )
                europe_report["transfers"] = europe_moves
            except Exception as europe_error:
                europe_report = {"error": str(europe_error)[:500]}

            league_by_division = {league.division: league for league in leagues}
            players_before_rollover = {
                str(player.id): player
                for player in await Player.find(Player.world_id == world_id).to_list()
            }
            with seeded_simulation((int(run.seed) + year_index + 1) % (2**63)):
                transition_a = await transition_season(SeasonTransitionRequest(
                    league_id=str(league_by_division[1].id), next_season=str(year + 1), world_id=world_id
                ))
                transition_b = await transition_season(SeasonTransitionRequest(
                    league_id=str(league_by_division[2].id), next_season=str(year + 1), world_id=world_id
                ))
            for player in transition_a.get("released_players", []):
                source = teams.get(str(player.get("from_team_id")))
                year_moves.append({
                    "player_id": player.get("player_id"), "player_name": player.get("name"),
                    "from_team_id": player.get("from_team_id"),
                    "from_team_name": source.name if source else None,
                    "to_team_id": None, "to_team_name": "Agente livre", "type": "contract_expired",
                    "value": 0, "market_value": player.get("market_value", 0),
                })
            for player in transition_a.get("returned_loans", []):
                previous = players_before_rollover.get(str(player.get("player_id")))
                source = teams.get(str(previous.team_id)) if previous and previous.team_id else None
                destination = teams.get(str(player.get("to_team_id")))
                year_moves.append({
                    "player_id": player.get("player_id"), "player_name": player.get("name"),
                    "from_team_id": str(source.id) if source else None,
                    "from_team_name": source.name if source else "Emprestado",
                    "to_team_id": str(destination.id) if destination else player.get("to_team_id"),
                    "to_team_name": destination.name if destination else "Clube de origem",
                    "type": "loan_return", "value": 0,
                })

            retirements = transition_a.get("retirements", {})
            for retired in retirements.get("retired", []):
                source = teams.get(str(retired.get("from_team_id")))
                year_moves.append({
                    "player_id": retired.get("player_id"), "player_name": retired.get("player_name"),
                    "from_team_id": retired.get("from_team_id"), "from_team_name": source.name if source else "Agente livre",
                    "to_team_id": None, "to_team_name": "Aposentadoria", "type": "retirement", "value": 0,
                    "reason": retired.get("reason"),
                })
            for moved in retirements.get("seeking_serie_b", []):
                source = teams.get(str(moved.get("from_team_id")))
                year_moves.append({
                    "player_id": moved.get("player_id"), "player_name": moved.get("player_name"),
                    "from_team_id": moved.get("from_team_id"), "from_team_name": source.name if source else "Clube",
                    "to_team_id": None, "to_team_name": "Mercado da Série B", "type": "seeking_serie_b", "value": 0,
                    "reason": moved.get("reason"),
                })
            for listed in retirements.get("listed_for_transfer", []):
                source = teams.get(str(listed.get("team_id")))
                year_moves.append({
                    "player_id": listed.get("player_id"), "player_name": listed.get("player_name"),
                    "from_team_id": listed.get("team_id"), "from_team_name": source.name if source else "Clube",
                    "to_team_id": listed.get("team_id"), "to_team_name": source.name if source else "Clube",
                    "type": "listed_for_transfer", "value": 0, "market_value": listed.get("market_value", 0),
                    "reason": listed.get("reason"),
                })
            contract_decisions = transition_a.get("contract_decisions", {})
            for released in contract_decisions.get("released", []):
                if not released.get("listed_for_transfer"):
                    continue
                source = teams.get(str(released.get("team_id")))
                year_moves.append({
                    "player_id": released.get("player_id"), "player_name": released.get("player_name"),
                    "from_team_id": released.get("team_id"), "from_team_name": source.name if source else "Clube",
                    "to_team_id": released.get("team_id"), "to_team_name": source.name if source else "Clube",
                    "type": "listed_for_transfer", "value": 0, "market_value": released.get("market_value", 0),
                    "reason": released.get("reason"),
                })

            promoted = []
            relegated = []
            for team_id in transition_b.get("promoted", []):
                old = teams.get(str(team_id))
                promoted.append({"team_id": str(team_id), "team_name": old.name if old else str(team_id), "from_series": "B", "to_series": "A"})
            for row in transition_b.get("relegated", []):
                relegated.append({"team_id": row["team_id"], "team_name": row["team_name"], "from_series": "A", "to_series": "B"})

            histories = await CoachHistory.find(
                CoachHistory.world_id == world_id, CoachHistory.season == season
            ).to_list()
            coach_changes = [
                _coach_change_row(change) for change in histories
                if change.reason in {"dismissal", "coach_hired", "coach_moved", "ai_hired_no_coach", "manager_moved"}
            ]
            sponsors = await Sponsorship.find(
                Sponsorship.world_id == world_id, Sponsorship.status == "active"
            ).to_list()
            sponsor_by_team = {item.team_id: item.sponsor_name for item in sponsors}
            academies = await YouthAcademy.find(YouthAcademy.world_id == world_id).to_list()
            youth_by_team = {academy.team_id: [] for academy in academies}

            contract_decisions = transition_a.get("contract_decisions", {})
            squad_sizes = {
                str(item.get("team_id")): item
                for item in transition_b.get("squad_sizes", [])
            }

            teams_after = await _team_index(world_id)
            club_reports = []
            for team_id, team in teams_after.items():
                coach = await get_in_world(Coach, team.coach_id, world_id) if team.coach_id else None
                entries = [move for move in year_moves if move.get("to_team_id") == team_id]
                exits = [move for move in year_moves if move.get("from_team_id") == team_id]
                squad = squad_sizes.get(team_id, {})
                club_reports.append({
                    "team_id": team_id,
                    "team_name": team.name,
                    "series_start": "A" if divisions_at_start.get(team_id) == 1 else "B" if divisions_at_start.get(team_id) == 2 else str(divisions_at_start.get(team_id) or "-"),
                    "series_end": "A" if team.division == 1 else "B" if team.division == 2 else str(team.division or "-"),
                    "position": positions.get(team_id),
                    "coach_name": coach.name if coach else None,
                    "entries": entries,
                    "exits": exits,
                    "coaches": [change for change in coach_changes if change["team_id"] == team_id],
                    "sponsor": sponsor_by_team.get(team_id),
                    "youth_promotions": youth_by_team.get(team_id, []),
                    "roster_size": squad.get("roster_size", len(team.starter_ids or []) + len(team.bench_ids or [])),
                    "goalkeepers": squad.get("goalkeepers"),
                    "squad_additions": squad.get("added", []),
                    "contract_renewed": [item for item in contract_decisions.get("renewed", []) if item.get("team_id") == team_id],
                    "contract_released": [item for item in contract_decisions.get("released", []) if item.get("team_id") == team_id],
                    "contract_refused": [item for item in contract_decisions.get("refused", []) if item.get("team_id") == team_id],
                })

            annual_reports.append({
                "year": year,
                "champions": champions,
                "europe": europe_report,
                "promoted": promoted,
                "relegated": relegated,
                "player_movements": year_moves,
                "coach_changes": coach_changes,
                "contract_decisions": contract_decisions,
                "retirements": retirements,
                "squad_sizes": [
                    {"team_id": team_id, "team_name": item.get("team_name"), "roster_size": item.get("roster_size"), "goalkeepers": item.get("goalkeepers")}
                    for team_id, item in sorted(squad_sizes.items(), key=lambda entry: str(entry[1].get("team_name", "")))
                ],
                "clubs": sorted(club_reports, key=lambda item: item["team_name"]),
            })

        run.seasons_completed = len(annual_reports)
        run.summary = {
            "mode": "career",
            "start_year": 2026,
            "years": annual_reports,
            "capability_gaps": [
                "A IA não escolhe nem fecha patrocínios; os clubes aparecem sem patrocinador até existir uma rotina automática.",
                "A IA não faz captação nem promoção automática de jogadores da base; a academia atual depende de ação manual.",
            ],
        }
        if run.status != "cancelled":
            run.status = "completed"
            run.progress = {**run.progress, "percent": 100.0}
    except Exception as exc:
        run.status = "failed"
        run.error = str(exc)[:1000]
    finally:
        run.completed_at = datetime.utcnow()
        await run.replace()
        if world_id:
            try:
                await _cleanup_world(world_id)
            except Exception as cleanup_error:
                run.error = (run.error or "")[:700] + f" | limpeza do mundo temporário falhou: {cleanup_error}"[:300]
                if run.status == "completed":
                    run.status = "failed"
                await run.replace()
