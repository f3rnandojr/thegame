import random
from datetime import datetime, timedelta
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from models.league   import League, Round, LeagueMatch
from models.standings import Standings
from models.team     import Team
from models.player   import Player, Position
from models.match    import Match, MatchInstructions, MatchResult
from models.user_team import UserTeam
from models.notification import Notification
from models.stadium  import Stadium
from models.transaction import Transaction
from services.tv_prize_service import award_final_prize_money, award_tv_upfront
from models.game_save import GameSave
from services.world_scope import get_in_world

router = APIRouter(tags=["league"])


def serialize_league(league: League) -> dict:
    data = league.dict()
    data["id"] = str(league.id)
    data["_id"] = str(league.id)
    return data


@router.get("/")
async def list_leagues(world_id: Optional[str] = Query(None)):
    leagues = await League.find(League.world_id == (world_id or "legacy")).to_list()
    return [serialize_league(l) for l in leagues]


class CreateLeagueRequest(BaseModel):
    world_id: str = "legacy"
    name:     str
    season:   str
    country:  str
    division: int
    team_ids: list[str]


class SimulateRoundRequest(BaseModel):
    round_number:  int
    user_team_id:  Optional[str] = None
    world_id: str = "legacy"


class SimulateUserMatchRequest(BaseModel):
    round_number:        int
    user_team_id:        Optional[str] = None
    match_instructions:  Optional[MatchInstructions] = None
    world_id: str = "legacy"


async def apply_match_to_standings(league_id: str, home_team_id: str, away_team_id: str, score: dict, world_id: str = "legacy"):
    h_goals = score["home"]
    a_goals = score["away"]

    if h_goals > a_goals:
        h_res, a_res = "W", "L"
    elif h_goals < a_goals:
        h_res, a_res = "L", "W"
    else:
        h_res = a_res = "D"

    for team_id, gf, ga, res in [
        (home_team_id, h_goals, a_goals, h_res),
        (away_team_id, a_goals, h_goals, a_res),
    ]:
        st = await Standings.find_one(
            Standings.league_id == league_id,
            Standings.team_id  == team_id,
            Standings.world_id == world_id,
        )
        if st:
            st.played         += 1
            st.goals_for      += gf
            st.goals_against  += ga
            st.goal_difference = st.goals_for - st.goals_against
            if res == "W":
                st.won    += 1
                st.points += 3
            elif res == "D":
                st.drawn  += 1
                st.points += 1
            else:
                st.lost   += 1
            st.form = (st.form + [res])[-5:]
            await st.replace()


async def update_standings_positions(league_id: str, world_id: str = "legacy"):
    rows = await Standings.find(Standings.league_id == league_id, Standings.world_id == world_id).to_list()
    rows.sort(key=lambda s: (-s.points, -s.goal_difference, -s.goals_for))
    for i, row in enumerate(rows):
        row.position = i + 1
        await row.replace()


async def calculate_attendance(home_team_id: str, league_id: str, world_id: str = "legacy") -> tuple[int, int]:
    stadium = await Stadium.find_one(Stadium.team_id == home_team_id, Stadium.world_id == world_id)
    if not stadium:
        return 0, 0

    rows = await Standings.find(Standings.league_id == league_id, Standings.world_id == world_id).to_list()
    rows.sort(key=lambda s: (-s.points, -s.goal_difference, -s.goals_for))
    position = 10
    for i, row in enumerate(rows):
        if row.team_id == home_team_id:
            position = i + 1
            break

    if position <= 4:
        ocupacao = random.uniform(0.85, 1.00)
    elif position <= 8:
        ocupacao = random.uniform(0.70, 0.95)
    elif position <= 12:
        ocupacao = random.uniform(0.45, 0.75)
    elif position <= 16:
        ocupacao = random.uniform(0.50, 0.70)
    else:
        ocupacao = random.uniform(0.20, 0.30)

    arq = stadium.sections.arquibancada
    cad = stadium.sections.cadeira
    cam = stadium.sections.camarote

    attendance = int(stadium.capacity * ocupacao)
    revenue = (
        int(arq.capacity * ocupacao) * arq.current_price +
        int(cad.capacity * ocupacao) * cad.current_price +
        int(cam.capacity * ocupacao) * cam.current_price
    )
    return attendance, revenue


def update_league_status_after_round(league: League, rnd: Round):
    if all(m.played for m in rnd.matches):
        rnd.status = "played"
    if league.status == "scheduled":
        league.status = "active"
    if all(r.status == "played" for r in league.rounds):
        league.status = "finished"


async def process_league_completion_if_finished(league: League, rnd: Round) -> list[dict]:
    await update_standings_positions(str(league.id), league.world_id)
    update_league_status_after_round(league, rnd)
    if league.status == "finished":
        return await award_final_prize_money(league)
    return []


async def apply_match_suspensions(team: Team, round_number: int) -> Team:
    suspended_ids = set()
    for pid in team.starter_ids + team.bench_ids:
        player = await get_in_world(Player, pid, team.world_id)
        if player and player.suspended_until_round >= round_number:
            suspended_ids.add(pid)

    if not suspended_ids:
        return team

    team.starter_ids = [pid for pid in team.starter_ids if pid not in suspended_ids]
    team.bench_ids = [pid for pid in team.bench_ids if pid not in suspended_ids]

    while len(team.starter_ids) < 11 and team.bench_ids:
        team.starter_ids.append(team.bench_ids.pop(0))

    return team


def _lineup_position_order(position: str) -> int:
    return {
        "GK": 0,
        "CB": 1,
        "LB": 2,
        "RB": 3,
        "CDM": 4,
        "CM": 5,
        "CAM": 6,
        "LW": 7,
        "RW": 8,
        "ST": 9,
    }.get(position, 10)


def _cpu_lineup_score(player: Player) -> float:
    stamina = float(getattr(player, "stamina", 100) or 100)
    overall = float(getattr(player, "overall", 0) or 0)
    if stamina < 45:
        return overall - 18
    if stamina < 60:
        return overall - 8
    if stamina < 75:
        return overall - 3
    return overall


async def apply_cpu_lineup_rotation(team: Team, persist: bool = True, player_cache: Optional[dict] = None) -> Team:
    roster_ids = list(dict.fromkeys([*(team.starter_ids or []), *(team.bench_ids or [])]))
    players = []
    for player_id in roster_ids:
        player = player_cache.get(str(player_id)) if player_cache is not None else await get_in_world(Player, player_id, team.world_id)
        if player:
            players.append(player)

    if len(players) <= 11:
        return team

    by_position: dict[str, list[Player]] = {}
    for player in players:
        position = player.position.value if hasattr(player.position, "value") else str(player.position)
        by_position.setdefault(position, []).append(player)

    desired = [
        ("GK", 1), ("CB", 2), ("LB", 1), ("RB", 1),
        ("CDM", 1), ("CM", 2), ("CAM", 1),
        ("LW", 1), ("RW", 1), ("ST", 1),
    ]
    selected: list[Player] = []
    selected_ids = set()

    for position, count in desired:
        candidates = sorted(by_position.get(position, []), key=_cpu_lineup_score, reverse=True)
        for candidate in candidates:
            if len([p for p in selected if (p.position.value if hasattr(p.position, "value") else str(p.position)) == position]) >= count:
                break
            if str(candidate.id) in selected_ids:
                continue
            selected.append(candidate)
            selected_ids.add(str(candidate.id))

    remaining = sorted(
        [player for player in players if str(player.id) not in selected_ids and player.position != Position.GK],
        key=_cpu_lineup_score,
        reverse=True,
    )
    for player in remaining:
        if len(selected) >= 11:
            break
        selected.append(player)
        selected_ids.add(str(player.id))

    if len(selected) < 11:
        for player in sorted(players, key=_cpu_lineup_score, reverse=True):
            if len(selected) >= 11:
                break
            if str(player.id) not in selected_ids:
                selected.append(player)
                selected_ids.add(str(player.id))

    selected.sort(key=lambda player: _lineup_position_order(player.position.value if hasattr(player.position, "value") else str(player.position)))
    starter_ids = [str(player.id) for player in selected[:11]]
    bench_ids = [str(player.id) for player in players if str(player.id) not in set(starter_ids)]
    bench_ids.sort(key=lambda pid: next((idx for idx, original in enumerate(roster_ids) if original == pid), 999))

    team.starter_ids = starter_ids
    team.bench_ids = bench_ids
    if persist:
        user_team = await UserTeam.find_one(UserTeam.world_id == team.world_id)
        if not user_team or str(team.id) != user_team.team_id:
            await team.replace()
    return team


async def reset_yellow_cards_on_second_turn(round_number: int, world_id: str = "legacy"):
    if round_number != 20:
        return

    players = await Player.find(Player.world_id == world_id).to_list()
    for player in players:
        if player.yellow_cards_season:
            player.yellow_cards_season = 0
            await player.replace()


async def expire_notifications_for_round(team_ids: list[str], round_number: int, world_id: str = "legacy"):
    notifications = await Notification.find(
        Notification.status == "PENDING",
        Notification.world_id == world_id,
    ).to_list()
    team_id_set = {str(team_id) for team_id in team_ids}
    now = datetime.utcnow()
    for notification in notifications:
        if str(notification.team_id) not in team_id_set:
            continue
        if notification.expires_at_round < round_number:
            notification.status = "EXPIRED"
            notification.updated_at = now
            await notification.replace()


async def apply_user_lineup(team: Team, lineup: Optional[dict]) -> Team:
    if not lineup:
        return team

    raw_starters = [str(pid) for pid in lineup.get("starter_ids", []) if pid]
    raw_bench = [str(pid) for pid in lineup.get("bench_ids", []) if pid]
    allowed_ids = set(team.starter_ids + team.bench_ids)

    starters = []
    for pid in raw_starters:
        if pid in allowed_ids and pid not in starters:
            starters.append(pid)

    bench = []
    for pid in raw_bench:
        if pid in allowed_ids and pid not in starters and pid not in bench:
            bench.append(pid)

    for pid in team.starter_ids + team.bench_ids:
        if pid not in starters and pid not in bench:
            bench.append(pid)

    if len(starters) < 11:
        promote = bench[: 11 - len(starters)]
        starters.extend(promote)
        bench = bench[len(promote):]

    team.starter_ids = starters[:11]
    team.bench_ids = bench
    return team


def get_season_start(country: str) -> datetime:
    year = datetime.utcnow().year
    if country == "Brasil":
        return datetime(year, 4, 1)
    else:
        return datetime(year, 8, 1)


def generate_calendar(team_ids: list[str], start_date: datetime) -> list[Round]:
    teams = list(team_ids)
    if len(teams) % 2 != 0:
        teams.append(None)
    n = len(teams)
    first_half = []
    for r in range(n - 1):
        matches = []
        for i in range(n // 2):
            home = teams[i]
            away = teams[n - 1 - i]
            if home and away:
                matches.append((home, away))
        first_half.append(matches)
        teams = [teams[0]] + [teams[-1]] + teams[1:-1]
    second_half = [
        [(away, home) for home, away in r]
        for r in first_half
    ]
    all_rounds = first_half + second_half
    rounds = []
    for idx, matches in enumerate(all_rounds):
        round_date = start_date + timedelta(weeks=idx)
        rounds.append(Round(
            round_number=idx + 1,
            matches=[
                LeagueMatch(
                    home_team_id=h,
                    away_team_id=a,
                    scheduled_date=round_date,
                )
                for h, a in matches
            ]
        ))
    return rounds


@router.post("/create")
async def create_league(req: CreateLeagueRequest):
    if req.world_id == "baseline":
        raise HTTPException(409, "O baseline é somente leitura; crie uma carreira para gerar ligas.")
    for tid in req.team_ids:
        if not await get_in_world(Team, tid, req.world_id):
            raise HTTPException(404, f"Time não encontrado: {tid}")

    start_date = get_season_start(req.country)
    rounds = generate_calendar(req.team_ids, start_date)

    league = League(
        name=req.name,
        season=req.season,
        country=req.country,
        division=req.division,
        teams=req.team_ids,
        world_id=req.world_id,
        rounds=rounds,
        status="scheduled",
    )
    await league.insert()

    league_id = str(league.id)
    for tid in req.team_ids:
        team = await get_in_world(Team, tid, req.world_id)
        await Standings(
            world_id=req.world_id,
            league_id=league_id,
            season_id=req.season,
            team_id=tid,
            team_name=team.name if team else tid,
        ).insert()

    tv_upfront = await award_tv_upfront(league)
    return {"league_id": league_id, "total_rounds": len(rounds), "tv_upfront": tv_upfront}


@router.get("/{league_id}")
async def get_league(league_id: str, world_id: str = "legacy"):
    league = await get_in_world(League, league_id, world_id)
    if not league:
        raise HTTPException(404, "Liga não encontrada")
    return serialize_league(league)


@router.get("/{league_id}/standings")
async def get_standings(league_id: str, world_id: str = "legacy"):
    rows = await Standings.find(Standings.league_id == league_id, Standings.world_id == world_id).to_list()
    rows.sort(key=lambda s: (-s.points, -s.goal_difference, -s.goals_for))
    logos_by_team_id = {}
    for team_id in {r.team_id for r in rows if r.team_id}:
        team = await get_in_world(Team, team_id, world_id)
        if team:
            logos_by_team_id[str(team.id)] = team.logo_url
    result = []
    for row in rows:
        data = row.dict()
        data["logo_url"] = logos_by_team_id.get(row.team_id, "")
        result.append(data)
    return result


@router.get("/{league_id}/player-leaders")
async def get_player_leaders(league_id: str, limit: int = 8, world_id: str = "legacy"):
    league = await get_in_world(League, league_id, world_id)
    if not league:
        raise HTTPException(404, "Liga nÃ£o encontrada")

    players = await Player.find({"team_id": {"$in": league.teams}, "world_id": world_id}).to_list()
    player_index = {p.name: p for p in players}
    team_names = {}
    for team_id in league.teams:
        team = await get_in_world(Team, team_id, world_id)
        if team:
            team_names[team_id] = team.name

    stats = {}

    def ensure_player(name: str, fallback_team_id: Optional[str] = None):
        player = player_index.get(name)
        team_id = player.team_id if player else fallback_team_id
        key = str(player.id) if player else f"{team_id or 'unknown'}:{name}"
        if key not in stats:
            stats[key] = {
                "player_id": str(player.id) if player else None,
                "player_name": name,
                "current_team_id": team_id,
                "team_name": team_names.get(team_id, team_id or "-"),
                "position": player.position.value if player and hasattr(player.position, "value") else (str(player.position) if player else None),
                "goals": 0,
                "assists": 0,
                "passes_attempted": 0,
                "passes_completed": 0,
                "tackles": 0,
                "yellow_cards": 0,
                "fouls": 0,
                "rating_total": 0.0,
                "rating_count": 0,
                "rating_average": 0.0,
            }
        return stats[key]

    for rnd in league.rounds:
        for league_match in rnd.matches:
            if not league_match.played or not league_match.match_id:
                continue
            match = await get_in_world(Match, league_match.match_id, league.world_id)
            if not match:
                continue

            side_team = {
                "home": league_match.home_team_id,
                "away": league_match.away_team_id,
            }

            for event in match.events:
                if not event.player_name:
                    continue
                row = ensure_player(event.player_name, side_team.get(event.team))
                if event.type == "goal":
                    row["goals"] += 1
                elif event.type == "assist":
                    row["assists"] += 1
                elif event.type == "tackle":
                    row["tackles"] += 1
                elif event.type == "yellow_card":
                    row["yellow_cards"] += 1
                elif event.type == "foul":
                    row["fouls"] += 1

            for name, pass_row in (match.pass_stats or {}).items():
                row = ensure_player(name)
                row["passes_attempted"] += int(pass_row.get("attempted", 0) or 0)
                row["passes_completed"] += int(pass_row.get("completed", 0) or 0)

            for name, rating in (match.player_ratings or {}).items():
                row = ensure_player(name)
                row["rating_total"] += float(rating or 0)
                row["rating_count"] += 1

    leaders = []
    for row in stats.values():
        if row["rating_count"] > 0:
            row["rating_average"] = round(row["rating_total"] / row["rating_count"], 2)
        row.pop("rating_total", None)
        row.pop("rating_count", None)
        leaders.append(row)

    def top_by(field: str, include_zero: bool = False):
        rows = [r for r in leaders if include_zero or r.get(field, 0) > 0]
        rows.sort(key=lambda r: (-r.get(field, 0), r["player_name"]))
        return rows[:limit]

    return {
        "goals": top_by("goals"),
        "assists": top_by("assists"),
        "passes_attempted": top_by("passes_attempted"),
        "passes_completed": top_by("passes_completed"),
        "tackles": top_by("tackles"),
        "yellow_cards": top_by("yellow_cards"),
        "fouls": top_by("fouls"),
        "ratings": top_by("rating_average"),
    }


async def simulate_league_round_matches(
    league: League,
    round_number: int,
    user_team_id: Optional[str] = None,
    skip_user_match: bool = True,
    through_date: Optional[datetime] = None,
) -> list[dict]:
    """Simula as partidas pendentes de `round_number`. Quando `through_date` e
    informado, so simula as partidas cujo scheduled_date ja chegou (rodada
    parcial - os dias sorteados de qui a seg podem estar em dias diferentes);
    sem ele, simula a rodada inteira (comportamento antigo, usado por quem
    ainda chama sem esse parametro)."""
    rnd = next((r for r in league.rounds if r.round_number == round_number), None)
    if not rnd:
        return []

    from engine.simulation import simulate_match
    from routes.match_route import update_player_stats

    results = []
    for m in rnd.matches:
        if m.played:
            continue
        if through_date is not None and m.scheduled_date and m.scheduled_date.date() > through_date.date():
            continue
        if skip_user_match and user_team_id and user_team_id in (m.home_team_id, m.away_team_id):
            continue

        home = await get_in_world(Team, m.home_team_id, league.world_id)
        away = await get_in_world(Team, m.away_team_id, league.world_id)
        if not home or not away:
            continue

        home = await apply_match_suspensions(home, round_number)
        away = await apply_match_suspensions(away, round_number)
        home = await apply_cpu_lineup_rotation(home)
        away = await apply_cpu_lineup_rotation(away)
        lineup_snapshot = {
            "home_lineup": {"starter_ids": home.starter_ids, "bench_ids": home.bench_ids},
            "away_lineup": {"starter_ids": away.starter_ids, "bench_ids": away.bench_ids},
            "cpu_rotation": True,
        }
        events, score, analysis, player_ratings, stamina_snapshots, pass_stats, opp_state = \
            await simulate_match(home, away, {})

        match_doc = Match(
            world_id=league.world_id,
            home_team_id=m.home_team_id,
            away_team_id=m.away_team_id,
            league_id=str(league.id),
            league_name=league.name,
            round_number=round_number,
            score=MatchResult(home=score["home"], away=score["away"]),
            events=events,
            analysis=analysis,
            player_ratings=player_ratings,
            stamina_snapshots={str(k): v for k, v in stamina_snapshots.items()},
            match_instructions=lineup_snapshot,
            pass_stats=pass_stats,
        )
        await match_doc.insert()
        await update_player_stats(match_doc, home, away, pass_stats, round_number)

        m.match_id = str(match_doc.id)
        m.played = True
        await apply_match_to_standings(str(league.id), m.home_team_id, m.away_team_id, score, league.world_id)
        from services.manager_service import review_match
        await review_match(league.world_id, m.home_team_id, m.away_team_id, int(score["home"]), int(score["away"]), str(league.id), round_number, league.season)
        await review_match(league.world_id, m.away_team_id, m.home_team_id, int(score["away"]), int(score["home"]), str(league.id), round_number, league.season)

        attendance, ticket_revenue = await calculate_attendance(m.home_team_id, str(league.id), league.world_id)
        match_doc.attendance = attendance
        match_doc.ticket_revenue = ticket_revenue
        await match_doc.replace()
        if ticket_revenue > 0:
            home_for_finance = await get_in_world(Team, m.home_team_id, league.world_id)
            if home_for_finance:
                home_for_finance.finances.balance += ticket_revenue
                await home_for_finance.replace()
                await Transaction(
                    world_id=league.world_id,
                    team_id=m.home_team_id,
                    team_name=home_for_finance.name,
                    type="credit",
                    category="ticket",
                    description=f"Bilheteria - Rodada {round_number}",
                    amount=ticket_revenue,
                    date=datetime.utcnow(),
                    reference_id=str(match_doc.id),
                    reference_type="match",
                ).insert()

        results.append({
            "league_id": str(league.id),
            "league_name": league.name,
            "home": home.name,
            "away": away.name,
            "score": score,
            "match_id": m.match_id,
            "attendance": attendance,
            "ticket_revenue": ticket_revenue,
        })

    final_prizes = await process_league_completion_if_finished(league, rnd)
    await expire_notifications_for_round(league.teams, round_number + 1, league.world_id)
    await league.replace()
    try:
        from routes.save_route import refresh_save_from_league
        saves = await GameSave.find(GameSave.world_id == league.world_id).to_list()
        for save in saves:
            if save.league_id == str(league.id) or save.user_team_id == user_team_id:
                await refresh_save_from_league(save)
    except Exception as exc:
        print(f"[SAVE SNAPSHOT] Falha ao atualizar saves: {exc}")

    if final_prizes:
        results.append({"league_id": str(league.id), "final_prizes": final_prizes})
    return results


async def parallel_calendar_leagues(base_league: League, round_number: int) -> list[League]:
    # Os jogos de uma rodada agora podem estar espalhados entre qui e seg
    # (sorteio por dia), entao "mesma rodada" compara a semana (ano+semana
    # ISO), nao mais a data exata de uma unica partida.
    round_item = next((r for r in base_league.rounds if r.round_number == round_number), None)
    base_date = min((m.scheduled_date for m in round_item.matches), default=None) if round_item else None
    base_week = base_date.isocalendar()[:2] if base_date else None
    leagues = await League.find(
        League.country == base_league.country,
        League.season == base_league.season,
        League.world_id == base_league.world_id,
    ).to_list()

    parallel = []
    for league in leagues:
        candidate_round = next((r for r in league.rounds if r.round_number == round_number), None)
        if not candidate_round:
            continue
        if base_week and candidate_round.matches:
            candidate_date = min(m.scheduled_date for m in candidate_round.matches)
            if candidate_date.isocalendar()[:2] != base_week:
                continue
        parallel.append(league)

    parallel.sort(key=lambda item: item.division or 99)
    return parallel


def due_round_numbers(league: League, through_date: datetime) -> list[int]:
    """Rodada "due" = tem pelo menos 1 partida nao jogada cujo dia sorteado ja
    chegou (os jogos de uma rodada podem estar espalhados entre qui e seg)."""
    due = []
    for round_item in league.rounds:
        if round_item.status == "played" or not round_item.matches:
            continue
        if any(
            not m.played and m.scheduled_date and m.scheduled_date.date() <= through_date.date()
            for m in round_item.matches
        ):
            due.append(round_item.round_number)
    return due


@router.post("/{league_id}/simulate-round")
async def simulate_round(league_id: str, req: SimulateRoundRequest):
    league = await get_in_world(League, league_id, req.world_id)
    if not league:
        raise HTTPException(404, "Liga não encontrada")

    rnd = next((r for r in league.rounds if r.round_number == req.round_number), None)
    if not rnd:
        raise HTTPException(404, f"Rodada {req.round_number} não encontrada")

    if req.world_id != "legacy":
        career_save = await GameSave.find_one(GameSave.world_id == req.world_id)
        user_team_id = career_save.manager_team_id if career_save and career_save.manager_employed else None
    elif req.user_team_id:
        user_team_id = req.user_team_id
    else:
        user_team = await UserTeam.find_one(UserTeam.world_id == req.world_id)
        user_team_id = user_team.team_id if user_team else None

    if not any(m.played for m in rnd.matches):
        await reset_yellow_cards_on_second_turn(req.round_number, req.world_id)

    base_date = rnd.matches[0].scheduled_date if rnd.matches else datetime.utcnow()
    results = []
    for calendar_league in await parallel_calendar_leagues(league, req.round_number):
        for due_round in due_round_numbers(calendar_league, base_date):
            due_round_item = next((r for r in calendar_league.rounds if r.round_number == due_round), None)
            if due_round_item and not any(m.played for m in due_round_item.matches):
                await reset_yellow_cards_on_second_turn(due_round, req.world_id)
            results.extend(await simulate_league_round_matches(
                calendar_league,
                due_round,
                user_team_id=user_team_id,
                skip_user_match=True,
            ))

    return {"round_number": req.round_number, "results": results}


@router.post("/{league_id}/simulate-user-match")
async def simulate_user_match(league_id: str, req: SimulateUserMatchRequest):
    league = await get_in_world(League, league_id, req.world_id)
    if not league:
        raise HTTPException(404, "Liga nÃ£o encontrada")

    from services.manager_service import backfill_and_review_coach_tenure
    await backfill_and_review_coach_tenure(req.world_id, league.season)

    career_save = await GameSave.find_one(GameSave.world_id == req.world_id) if req.world_id != "legacy" else None
    if career_save and not career_save.manager_employed:
        raise HTTPException(409, "Você está sem clube. Aceite uma proposta para comandar uma partida.")

    rnd = next((r for r in league.rounds if r.round_number == req.round_number), None)
    if not rnd:
        raise HTTPException(404, f"Rodada {req.round_number} nÃ£o encontrada")

    if req.user_team_id:
        user_team_id = req.user_team_id
    else:
        user_team = await UserTeam.find_one(UserTeam.world_id == req.world_id)
        user_team_id = user_team.team_id if user_team else None
    if not user_team_id:
        raise HTTPException(400, "Time do usuÃ¡rio nÃ£o definido")

    if not any(m.played for m in rnd.matches):
        await reset_yellow_cards_on_second_turn(req.round_number, req.world_id)

    played_user_match = next(
        (
            m for m in rnd.matches
            if m.played and m.match_id and user_team_id in (m.home_team_id, m.away_team_id)
        ),
        None,
    )
    if played_user_match:
        match_doc = await get_in_world(Match, played_user_match.match_id, league.world_id)
        if match_doc:
            return {
                "match_id": str(match_doc.id),
                "league_id": league_id,
                "round_number": req.round_number,
                "home_team_id": played_user_match.home_team_id,
                "away_team_id": played_user_match.away_team_id,
                "score": match_doc.score.dict(),
                "events": [e.dict() for e in match_doc.events],
                "analysis": [a.dict() for a in match_doc.analysis],
                "player_ratings": match_doc.player_ratings,
                "stamina_snapshots": match_doc.stamina_snapshots,
            }

    user_match = next(
        (
            m for m in rnd.matches
            if not m.played and user_team_id in (m.home_team_id, m.away_team_id)
        ),
        None,
    )
    if not user_match:
        raise HTTPException(404, "Partida pendente do usuÃ¡rio nÃ£o encontrada nessa rodada")

    home = await get_in_world(Team, user_match.home_team_id, league.world_id)
    away = await get_in_world(Team, user_match.away_team_id, league.world_id)
    if not home or not away:
        raise HTTPException(404, "Times da partida nÃ£o encontrados")

    home = await apply_match_suspensions(home, req.round_number)
    away = await apply_match_suspensions(away, req.round_number)
    match_instructions = (
        req.match_instructions.model_dump(exclude_none=True)
        if req.match_instructions else {}
    )
    user_lineup = match_instructions.get("user_lineup")
    if user_team_id == user_match.home_team_id:
        away = await apply_cpu_lineup_rotation(away)
        home = await apply_user_lineup(home, user_lineup)
    elif user_team_id == user_match.away_team_id:
        home = await apply_cpu_lineup_rotation(home)
        away = await apply_user_lineup(away, user_lineup)
    else:
        home = await apply_cpu_lineup_rotation(home)
        away = await apply_cpu_lineup_rotation(away)
    match_instructions["home_lineup"] = {"starter_ids": home.starter_ids, "bench_ids": home.bench_ids}
    match_instructions["away_lineup"] = {"starter_ids": away.starter_ids, "bench_ids": away.bench_ids}

    from engine.simulation import simulate_match

    events, score, analysis, player_ratings, stamina_snapshots, pass_stats, opp_state = \
        await simulate_match(home, away, match_instructions)

    match_doc = Match(
        world_id=league.world_id,
        home_team_id=user_match.home_team_id,
        away_team_id=user_match.away_team_id,
        league_id=league_id,
        league_name=league.name,
        round_number=req.round_number,
        score=MatchResult(home=score["home"], away=score["away"]),
        events=events,
        analysis=analysis,
            player_ratings=player_ratings,
            stamina_snapshots={str(k): v for k, v in stamina_snapshots.items()},
            match_instructions=match_instructions,
            pass_stats=pass_stats,
        )
    await match_doc.insert()

    if opp_state:
        opp_state.match_id = str(match_doc.id)
        opp_state.updated_at = datetime.utcnow()
        await opp_state.replace()

    from routes.match_route import update_player_stats
    await update_player_stats(match_doc, home, away, pass_stats, req.round_number)

    user_match.match_id = str(match_doc.id)
    user_match.played = True
    await apply_match_to_standings(
        league_id,
        user_match.home_team_id,
        user_match.away_team_id,
        score,
        league.world_id,
    )
    from services.manager_service import review_match
    await review_match(league.world_id, user_match.home_team_id, user_match.away_team_id, int(score["home"]), int(score["away"]), league_id, req.round_number, league.season)
    await review_match(league.world_id, user_match.away_team_id, user_match.home_team_id, int(score["away"]), int(score["home"]), league_id, req.round_number, league.season)
    final_prizes = await process_league_completion_if_finished(league, rnd)

    attendance, ticket_revenue = await calculate_attendance(user_match.home_team_id, league_id, league.world_id)
    match_doc.attendance = attendance
    match_doc.ticket_revenue = ticket_revenue
    await match_doc.replace()
    if ticket_revenue > 0:
        home_for_finance = await get_in_world(Team, user_match.home_team_id, league.world_id)
        if home_for_finance:
            home_for_finance.finances.balance += ticket_revenue
            await home_for_finance.replace()
            await Transaction(
                    world_id=league.world_id,
                team_id=user_match.home_team_id,
                team_name=home_for_finance.name,
                type="credit",
                category="ticket",
                description=f"Bilheteria - Rodada {req.round_number}",
                amount=ticket_revenue,
                date=datetime.utcnow(),
                reference_id=str(match_doc.id),
                reference_type="match",
            ).insert()

    await expire_notifications_for_round(league.teams, req.round_number + 1, league.world_id)
    await league.replace()
    try:
        from routes.training_route import process_team_training, TrainingPayload
        await process_team_training(TrainingPayload(
            team_id=user_team_id, world_id=league.world_id,
            current_season=league.season, current_round=req.round_number,
        ))
    except HTTPException:
        pass
    try:
        from routes.save_route import refresh_save_from_league
        saves = await GameSave.find(GameSave.world_id == league.world_id).to_list()
        for save in saves:
            if save.league_id == str(league.id) or save.user_team_id == user_team_id:
                await refresh_save_from_league(save)
    except Exception as exc:
        print(f"[SAVE SNAPSHOT] Falha ao atualizar saves: {exc}")

    base_date = user_match.scheduled_date or datetime.utcnow()
    parallel_results = []
    for calendar_league in await parallel_calendar_leagues(league, req.round_number):
        for due_round in due_round_numbers(calendar_league, base_date):
            due_round_item = next((r for r in calendar_league.rounds if r.round_number == due_round), None)
            if due_round_item and not any(m.played for m in due_round_item.matches):
                await reset_yellow_cards_on_second_turn(due_round, req.world_id)
            parallel_results.extend(await simulate_league_round_matches(
                calendar_league,
                due_round,
                user_team_id=user_team_id,
                skip_user_match=True,
                through_date=base_date,
            ))

    return {
        "match_id": str(match_doc.id),
        "league_id": league_id,
        "round_number": req.round_number,
        "home_team_id": user_match.home_team_id,
        "away_team_id": user_match.away_team_id,
        "score": score,
        "events": [e.dict() for e in events],
        "analysis": [a.dict() for a in analysis],
        "player_ratings": player_ratings,
        "stamina_snapshots": {str(k): v for k, v in stamina_snapshots.items()},
        "attendance": attendance,
        "ticket_revenue": ticket_revenue,
        "final_prizes": final_prizes,
        "parallel_results": parallel_results,
    }
