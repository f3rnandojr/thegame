from datetime import datetime

from models.league import League
from models.standings import Standings
from models.team import Team
from models.transaction import Transaction
from services.world_scope import get_in_world


TV_UPFRONT_BY_DIVISION = {
    1: 40_000_000,
    2: 7_000_000,
}

SERIE_A_PRIZE_BY_POSITION = {
    1: 45_000_000,
    2: 42_000_000,
    3: 35_000_000,
    4: 32_000_000,
    5: 30_000_000,
    6: 28_000_000,
    7: 25_000_000,
    8: 23_000_000,
    9: 21_000_000,
    10: 20_000_000,
    11: 19_000_000,
    12: 18_000_000,
    13: 15_000_000,
    14: 13_000_000,
    15: 12_000_000,
    16: 10_000_000,
}


def serie_b_prize_by_position(position: int) -> int:
    if position == 1:
        return 4_000_000
    if position >= 17:
        return 0

    remaining_pool = 3_000_000
    weights = {pos: 17 - pos for pos in range(2, 17)}
    weight_sum = sum(weights.values())
    prizes = {
        pos: int(round((remaining_pool * weight / weight_sum) / 1_000) * 1_000)
        for pos, weight in weights.items()
    }
    prizes[16] += remaining_pool - sum(prizes.values())
    return max(0, prizes.get(position, 0))


def prize_amount_for_position(division: int, position: int) -> int:
    if position <= 0:
        return 0
    if division == 1:
        return SERIE_A_PRIZE_BY_POSITION.get(position, 0)
    if division == 2:
        return serie_b_prize_by_position(position)
    return 0


async def award_tv_upfront(league: League) -> list[dict]:
    amount = TV_UPFRONT_BY_DIVISION.get(int(league.division or 0), 0)
    if amount <= 0:
        return []

    awarded = []
    now = datetime.utcnow()
    for team_id in league.teams:
        existing = await Transaction.find_one(
            Transaction.team_id == team_id,
            Transaction.category == "tv_rights_upfront",
            Transaction.reference_id == str(league.id),
            Transaction.reference_type == "league",
            Transaction.world_id == league.world_id,
        )
        if existing:
            continue

        team = await get_in_world(Team, team_id, league.world_id)
        if not team:
            continue

        team.finances.balance += amount
        await team.replace()
        await Transaction(
            team_id=team_id,
            team_name=team.name,
            type="income",
            category="tv_rights_upfront",
            description="Cota de TV Antecipada - Início da Temporada",
            amount=amount,
            date=now,
            reference_id=str(league.id),
            reference_type="league",
            world_id=league.world_id,
        ).insert()
        awarded.append({"team_id": team_id, "team_name": team.name, "amount": amount})
    return awarded


async def award_final_prize_money(league: League) -> list[dict]:
    rows = await Standings.find(Standings.league_id == str(league.id), Standings.world_id == league.world_id).to_list()
    rows.sort(key=lambda s: (s.position or 999, -s.points, -s.goal_difference, -s.goals_for, s.team_name))
    awarded = []
    now = datetime.utcnow()

    for index, row in enumerate(rows, start=1):
        position = row.position or index
        amount = prize_amount_for_position(int(league.division or 0), position)
        existing = await Transaction.find_one(
            Transaction.team_id == row.team_id,
            Transaction.category == "prize_money",
            Transaction.reference_id == str(league.id),
            Transaction.reference_type == "league",
            Transaction.world_id == league.world_id,
        )
        if existing:
            continue

        team = await get_in_world(Team, row.team_id, league.world_id)
        if not team:
            continue

        if amount > 0:
            team.finances.balance += amount
            await team.replace()

        await Transaction(
            team_id=row.team_id,
            team_name=team.name,
            type="income",
            category="prize_money",
            description=f"Premiação Final do Campeonato - {position}º Lugar",
            amount=amount,
            date=now,
            reference_id=str(league.id),
            reference_type="league",
            world_id=league.world_id,
        ).insert()
        awarded.append({
            "team_id": row.team_id,
            "team_name": team.name,
            "position": position,
            "amount": amount,
        })
    return awarded
