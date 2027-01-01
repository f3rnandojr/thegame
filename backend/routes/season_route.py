from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from datetime import datetime

from models.coach import Coach
from models.league import League
from models.game_state import GameState
from models.player import Player, PlayerStatus
from models.standings import Standings
from models.sponsorship import Sponsorship
from models.team import Team
from models.user_team import UserTeam
from services.league_service import create_league_with_calendar, league_is_complete, sort_standings
from services.tv_prize_service import award_final_prize_money
from services.world_scope import get_in_world
from services.manager_service import adjust_manager_reputation, apply_end_season_coach_rules, season_goal
from services.coach_rules import (
    TITLE_REPUTATION_BONUS, PROMOTION_REPUTATION_BONUS, RELEGATION_REPUTATION_PENALTY,
    GOAL_EXCEEDED_REPUTATION_BONUS, GOAL_MISSED_REPUTATION_PENALTY,
)
from services.contract_rules import (
    evaluate_expiring_contracts,
    ensure_minimum_squads,
    apply_player_morale_outcome,
    apply_season_retirement_rules,
    notify_user_expiring_contracts,
    auto_renew_club_sponsorships,
)


router = APIRouter(tags=["season"])


class SeasonTransitionRequest(BaseModel):
    league_id: str
    next_season: str = "2027"
    relegation_slots: int = 2
    world_id: str = "legacy"


def league_display_name(country: str, division: int, season: str) -> str:
    if country == "Brasil":
        series = "A" if division == 1 else "B" if division == 2 else str(division)
        return f"Campeonato Brasileiro Serie {series} {season}"
    return f"{country} Divisao {division} {season}"


async def final_table(league_id: str, world_id: str) -> list[Standings]:
    rows = await Standings.find(Standings.league_id == league_id, Standings.world_id == world_id).to_list()
    return sort_standings(rows)


async def find_lower_division_promoted(source_league: League, slots: int) -> list[str]:
    lower_leagues = await League.find(
        League.country == source_league.country,
        League.division == source_league.division + 1,
        League.season == source_league.season,
        League.world_id == source_league.world_id,
    ).to_list()

    lower_leagues.sort(key=lambda league: 0 if league_is_complete(league) else 1)
    for league in lower_leagues:
        table = await final_table(str(league.id), source_league.world_id)
        promoted = [row.team_id for row in table[:slots]]
        if len(promoted) >= slots:
            return promoted[:slots]

    fallback_teams = await Team.find(
        Team.country == source_league.country,
        Team.division == source_league.division + 1,
        Team.world_id == source_league.world_id,
    ).to_list()
    return [str(team.id) for team in fallback_teams[:slots]]


async def find_upper_division_relegated(source_league: League, slots: int) -> list[Standings]:
    upper_leagues = await League.find(
        League.country == source_league.country,
        League.division == source_league.division - 1,
        League.season == source_league.season,
        League.world_id == source_league.world_id,
    ).to_list()

    upper_leagues.sort(key=lambda league: 0 if league_is_complete(league) else 1)
    for league in upper_leagues:
        table = await final_table(str(league.id), source_league.world_id)
        relegated = table[-slots:]
        if len(relegated) >= slots:
            return relegated

    return []


async def remove_player_from_team_roster(player_id: str, team_id: str | None, world_id: str):
    if not team_id:
        return
    team = await get_in_world(Team, team_id, world_id)
    if not team:
        return
    team.starter_ids = [pid for pid in (team.starter_ids or []) if pid != player_id]
    team.bench_ids = [pid for pid in (team.bench_ids or []) if pid != player_id]
    await team.replace()


async def add_player_to_team_bench(player_id: str, team_id: str | None, world_id: str):
    if not team_id:
        return
    team = await get_in_world(Team, team_id, world_id)
    if not team:
        return
    if player_id not in (team.starter_ids or []) and player_id not in (team.bench_ids or []):
        team.bench_ids.append(player_id)
        await team.replace()


async def rebuild_team_rosters(world_id: str):
    teams = await Team.find(Team.world_id == world_id).to_list()
    players = await Player.find(Player.world_id == world_id).to_list()
    players_by_team = {}
    for player in players:
        if player.team_id:
            players_by_team.setdefault(player.team_id, []).append(str(player.id))

    for team in teams:
        team_id = str(team.id)
        contracted_ids = set(players_by_team.get(team_id, []))
        current_order = list(dict.fromkeys([*(team.starter_ids or []), *(team.bench_ids or [])]))
        ordered = [pid for pid in current_order if pid in contracted_ids]
        ordered.extend(pid for pid in players_by_team.get(team_id, []) if pid not in ordered)
        team.starter_ids = ordered[:11]
        team.bench_ids = ordered[11:]
        await team.replace()


async def apply_roster_contract_rollover(next_season: str, world_id: str):
    season_start = datetime(int(str(next_season)[:4]), 1, 1)
    returned_loans = []
    released_players = []

    players = await Player.find(Player.world_id == world_id).to_list()
    for player in players:
        player_id = str(player.id)

        if player.owner_team_id and player.loan_end and player.loan_end < season_start:
            loan_team_id = player.team_id
            owner_team_id = player.owner_team_id
            await remove_player_from_team_roster(player_id, loan_team_id, world_id)
            player.team_id = owner_team_id
            player.owner_team_id = None
            player.loan_end = None
            player.joined_team_at = season_start
            player.status = PlayerStatus.CONTRATADO
            await player.replace()
            await add_player_to_team_bench(player_id, owner_team_id, world_id)
            returned_loans.append({"player_id": player_id, "name": player.name, "to_team_id": owner_team_id})

        if player.contract_end and player.contract_end < season_start:
            await remove_player_from_team_roster(player_id, player.team_id, world_id)
            released_players.append({"player_id": player_id, "name": player.name, "from_team_id": player.team_id, "market_value": player.market_value})
            player.team_id = None
            player.owner_team_id = None
            player.loan_end = None
            player.status = PlayerStatus.LIVRE
            await player.replace()

    await rebuild_team_rosters(world_id)
    return {"returned_loans": returned_loans, "released_players": released_players}


async def expire_sponsorships_for_season(next_season: str, world_id: str):
    season_start = datetime(int(str(next_season)[:4]), 1, 1)
    expired = await Sponsorship.find(
        Sponsorship.status == "active",
        Sponsorship.end_date < season_start,
        Sponsorship.world_id == world_id,
    ).to_list()
    for sponsorship in expired:
        sponsorship.status = "expired"
        await sponsorship.replace()
    return [{"sponsorship_id": str(s.id), "sponsor_name": s.sponsor_name, "team_id": s.team_id} for s in expired]


async def set_game_state_season(next_season: str, world_id: str):
    state = await GameState.find_one(GameState.user_id == "default", GameState.world_id == world_id)
    if not state:
        state = GameState(user_id="default", world_id=world_id)
        await state.insert()
    state.current_season = int(str(next_season)[:4])
    state.current_day = 1
    state.current_phase = "preseason"
    state.updated_at = datetime.utcnow()
    await state.replace()


@router.get("/transition/status")
async def transition_status(league_id: str, world_id: str = "legacy"):
    league = await get_in_world(League, league_id, world_id)
    if not league:
        raise HTTPException(404, "Liga nao encontrada")

    existing_next = await League.find_one(
        League.country == league.country,
        League.division == league.division,
        League.season == str(int(str(league.season)[:4]) + 1),
        League.world_id == world_id,
    )

    return {
        "league_id": league_id,
        "season": league.season,
        "division": league.division,
        "complete": league_is_complete(league),
        "can_transition": league_is_complete(league) and existing_next is None,
        "next_league_id": str(existing_next.id) if existing_next else None,
    }


@router.post("/transition")
async def transition_season(req: SeasonTransitionRequest):
    league = await get_in_world(League, req.league_id, req.world_id)
    if not league:
        raise HTTPException(404, "Liga nao encontrada")
    if not league_is_complete(league):
        raise HTTPException(400, "Campeonato ainda nao foi finalizado")

    next_season = req.next_season or str(int(str(league.season)[:4]) + 1)
    existing_next = await League.find_one(
        League.country == league.country,
        League.division == league.division,
        League.season == next_season,
        League.world_id == req.world_id,
    )
    if existing_next:
        return {
            "status": "ALREADY_EXISTS",
            "message": f"Campeonato {next_season} ja existe",
            "next_league_id": str(existing_next.id),
        }

    final_prizes = await award_final_prize_money(league)
    table = await final_table(str(league.id), req.world_id)
    teams_before_transition = await Team.find(Team.world_id == req.world_id).to_list()
    divisions_by_team = {str(team.id): team.division for team in teams_before_transition}
    if len(table) < req.relegation_slots:
        raise HTTPException(400, "Classificacao insuficiente para aplicar acesso/rebaixamento")

    promoted_ids = []
    relegated_rows = []
    next_team_ids = list(league.teams)

    if league.division == 1:
        relegated_rows = table[-req.relegation_slots:]
        promoted_ids = await find_lower_division_promoted(league, req.relegation_slots)
        if len(promoted_ids) < req.relegation_slots:
            raise HTTPException(400, "Nao ha times suficientes para acesso")

        relegated_ids = [row.team_id for row in relegated_rows]
        next_team_ids = [team_id for team_id in league.teams if team_id not in relegated_ids]
        next_team_ids.extend(promoted_ids)

        for team_id in relegated_ids:
            team = await get_in_world(Team, team_id, req.world_id)
            if team:
                team.division = league.division + 1
                await team.replace()

        for team_id in promoted_ids:
            team = await get_in_world(Team, team_id, req.world_id)
            if team:
                team.division = league.division
                await team.replace()
    else:
        promoted_rows = table[:req.relegation_slots]
        promoted_ids = [row.team_id for row in promoted_rows]
        relegated_rows = await find_upper_division_relegated(league, req.relegation_slots)
        if len(relegated_rows) < req.relegation_slots:
            raise HTTPException(400, "Nao ha times rebaixados suficientes da divisao superior")

        relegated_ids = [row.team_id for row in relegated_rows]
        next_team_ids = [team_id for team_id in league.teams if team_id not in promoted_ids]
        next_team_ids.extend(relegated_ids)

        for team_id in promoted_ids:
            team = await get_in_world(Team, team_id, req.world_id)
            if team:
                team.division = league.division - 1
                await team.replace()

        for team_id in relegated_ids:
            team = await get_in_world(Team, team_id, req.world_id)
            if team:
                team.division = league.division
                await team.replace()

    source_season_year = int(str(league.season)[:4])
    state = await GameState.find_one(GameState.user_id == "default", GameState.world_id == req.world_id)
    retirement_results = {"retired": [], "seeking_serie_b": [], "vacated_team_ids": []}
    # Both divisional transitions run separately; retire and reset injury totals once per season.
    user_team = await UserTeam.find_one(UserTeam.world_id == req.world_id)
    first_division_transition = not state or int(state.current_season) == source_season_year
    if first_division_transition and user_team:
        await notify_user_expiring_contracts(req.world_id, datetime(source_season_year, 12, 31))
    if first_division_transition:
        for coach in await Coach.find(Coach.world_id == req.world_id, Coach.available == True).to_list():  # noqa: E712
            coach.unemployed_seasons = int(getattr(coach, "unemployed_seasons", 0) or 0) + 1
            await coach.replace()
    contract_decisions = await evaluate_expiring_contracts(
        req.world_id,
        next_season,
        str(user_team.team_id) if user_team else None,
    )
    if first_division_transition:
        retirement_results = await apply_season_retirement_rules(
            req.world_id,
            source_season_year,
            next_season,
            divisions_by_team,
            user_team_id=str(user_team.team_id) if user_team else None,
        )

    position_by_team = {row.team_id: index + 1 for index, row in enumerate(table)}
    title_team_id = str(table[0].team_id) if table else None
    morale_changes = []
    affected_team_ids = set(league.teams)
    goal_outcome_by_team: dict[str, bool | None] = {}
    for team_id in affected_team_ids:
        team = await get_in_world(Team, team_id, req.world_id)
        if not team:
            continue
        goal = team.season_goal or season_goal(team.division, team.prestige)
        place = position_by_team.get(team_id)
        was_promoted = team_id in promoted_ids
        was_relegated = any(str(row.team_id) == str(team_id) for row in relegated_rows)
        goal_met = (
            (goal == "title" and team_id == title_team_id)
            or (goal == "promotion" and was_promoted)
            or (goal == "mid_table" and place is not None and 5 <= place <= 12)
            or (goal == "avoid_relegation" and not was_relegated)
        )
        size = len(table) or len(affected_team_ids)
        well_below = (
            was_relegated
            or (goal in ("title", "promotion", "mid_table") and place is not None and size and place > size * 0.75)
        )
        goal_outcome_by_team[str(team_id)] = True if goal_met else (False if well_below else None)
        morale_changes.append(await apply_player_morale_outcome(
            req.world_id,
            str(team_id),
            title=team_id == title_team_id,
            promoted=was_promoted,
            relegated=was_relegated,
            goal_met=goal_met,
        ))

    reputation_events: list[tuple[str, int, str]] = []
    if table:
        reputation_events.append((table[0].team_id, TITLE_REPUTATION_BONUS, "league_title"))
    for team_id in promoted_ids:
        reputation_events.append((team_id, PROMOTION_REPUTATION_BONUS, "promotion"))
    for row in relegated_rows:
        reputation_events.append((row.team_id, RELEGATION_REPUTATION_PENALTY, "relegation"))
    already_covered = {str(team_id) for team_id, _, _ in reputation_events}
    for team_id, outcome in goal_outcome_by_team.items():
        if team_id in already_covered or outcome is None:
            continue
        delta = GOAL_EXCEEDED_REPUTATION_BONUS if outcome else GOAL_MISSED_REPUTATION_PENALTY
        reason = "season_goal_exceeded" if outcome else "season_goal_missed"
        reputation_events.append((team_id, delta, reason))
    for team_id, delta, reason in reputation_events:
        team = await get_in_world(Team, team_id, req.world_id)
        if team:
            team.season_goal = season_goal(team.division, team.prestige)
            await team.replace()
            competition = league_display_name(league.country, league.division, league.season) if reason == "league_title" else None
            await adjust_manager_reputation(req.world_id, team_id, delta, reason, next_season, competition)

    next_league = await create_league_with_calendar(
        name=league_display_name(league.country, league.division, next_season),
        season=next_season,
        country=league.country,
        division=league.division,
        team_ids=next_team_ids,
        world_id=req.world_id,
    )
    rollover = await apply_roster_contract_rollover(next_season, req.world_id)
    squad_sizes = await ensure_minimum_squads(
        req.world_id,
        next_season,
        academy_only_team_ids=set(retirement_results.get("vacated_team_ids", [])),
    )
    expired_sponsorships = await expire_sponsorships_for_season(next_season, req.world_id)
    signed_sponsorships = await auto_renew_club_sponsorships(req.world_id, next_season, next_team_ids)
    await set_game_state_season(next_season, req.world_id)
    await apply_end_season_coach_rules(
        req.world_id,
        league.country,
        league.season,
        promoted_team_ids={str(team_id) for team_id in promoted_ids},
        relegated_team_ids={str(row.team_id) for row in relegated_rows},
    )

    return {
        "status": "SUCCESS",
        "message": f"Campeonato {next_season} criado",
        "source_league_id": str(league.id),
        "next_league_id": str(next_league.id),
        "next_season": next_season,
        "relegated": [{"team_id": row.team_id, "team_name": row.team_name} for row in relegated_rows],
        "promoted": promoted_ids,
        "teams": next_team_ids,
        "final_prizes": final_prizes,
        "returned_loans": rollover["returned_loans"],
        "released_players": rollover["released_players"],
        "contract_decisions": contract_decisions,
        "retirements": retirement_results,
        "morale_changes": morale_changes,
        "squad_sizes": squad_sizes,
        "expired_sponsorships": expired_sponsorships,
        "signed_sponsorships": signed_sponsorships,
    }
