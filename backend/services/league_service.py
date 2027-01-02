from datetime import datetime, timedelta

from models.league import League, Round, LeagueMatch
from models.standings import Standings
from models.team import Team
from services.tv_prize_service import award_tv_upfront
from services.world_scope import get_in_world


def get_season_start(country: str, season: str | None = None) -> datetime:
    # Acompanha o relogio do jogo: clube europeu comeca 1/ago (janela de
    # transferencia de verao logo antes), Brasil/America do Sul continua 1/abr.
    from services.europe_lab_service import EUROPE_COUNTRIES  # import tardio evita ciclo

    year = int(str(season or datetime.utcnow().year)[:4])
    if country in EUROPE_COUNTRIES:
        return datetime(year, 8, 1)
    return datetime(year, 4, 1)


def generate_calendar(team_ids: list[str], start_date: datetime) -> list[Round]:
    teams = list(team_ids)
    if len(teams) % 2 != 0:
        teams.append(None)
    n = len(teams)
    first_half = []
    for _ in range(n - 1):
        matches = []
        for i in range(n // 2):
            home = teams[i]
            away = teams[n - 1 - i]
            if home and away:
                matches.append((home, away))
        first_half.append(matches)
        teams = [teams[0]] + [teams[-1]] + teams[1:-1]

    second_half = [[(away, home) for home, away in round_matches] for round_matches in first_half]
    all_rounds = first_half + second_half

    rounds = []
    for idx, matches in enumerate(all_rounds):
        round_date = start_date + timedelta(weeks=idx)
        rounds.append(Round(
            round_number=idx + 1,
            matches=[
                LeagueMatch(home_team_id=home, away_team_id=away, scheduled_date=round_date)
                for home, away in matches
            ],
        ))
    return rounds


def sort_standings(rows: list[Standings]) -> list[Standings]:
    return sorted(rows, key=lambda s: (-s.points, -s.goal_difference, -s.goals_for, s.team_name))


def league_is_complete(league: League) -> bool:
    return bool(league.rounds) and all(round_item.status == "played" for round_item in league.rounds)


async def create_league_with_calendar(
    name: str,
    season: str,
    country: str,
    division: int,
    team_ids: list[str],
    world_id: str = "legacy",
) -> League:
    for team_id in team_ids:
        team = await get_in_world(Team, team_id, world_id)
        if not team:
            raise ValueError(f"Time nao encontrado: {team_id}")

    rounds = generate_calendar(team_ids, get_season_start(country, season))
    league = League(
        name=name,
        season=season,
        country=country,
        division=division,
        teams=team_ids,
        rounds=rounds,
        status="scheduled",
        world_id=world_id,
    )
    await league.insert()

    league_id = str(league.id)
    for team_id in team_ids:
        team = await get_in_world(Team, team_id, world_id)
        await Standings(
            league_id=league_id,
            season_id=season,
            team_id=team_id,
            team_name=team.name if team else team_id,
            world_id=world_id,
        ).insert()

    await award_tv_upfront(league)
    return league
