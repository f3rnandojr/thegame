from datetime import datetime

from models.league import League
from models.standings import Standings
from models.team import Team
from models.transaction import Transaction
from services.world_scope import get_in_world


# --- Tudo em euro. Tudo editavel so mexendo nos numeros abaixo. ---
# TV antecipada e premiacao de campeao, por pais, divisao 1. Divisao 2 = 20%
# da divisao 1 (Brasil ja tinha sua propria proporcao, so convertida /6).
TV_UPFRONT_BY_COUNTRY_DIV1 = {
    "Brasil": 6_666_667,       # 40.000.000 BRL / 6
    "Inglaterra": 100_000_000,
    "Espanha": 60_000_000,
    "Itália": 60_000_000,
    "Alemanha": 60_000_000,
    "França": 40_000_000,
}
TV_UPFRONT_DIV2_RATIO = 0.20
TV_UPFRONT_DIV2_BRASIL = 1_166_667  # 7.000.000 BRL / 6 (mantem a proporcao propria do Brasil)

CHAMPION_PRIZE_BY_COUNTRY = {
    "Brasil": 7_500_000,       # 45.000.000 BRL / 6
    "Inglaterra": 50_000_000,
    "Espanha": 30_000_000,
    "Itália": 30_000_000,
    "Alemanha": 30_000_000,
    "França": 20_000_000,
}
DEFAULT_COUNTRY = "Brasil"

# Forma da distribuicao por posicao (divisao 1), em proporcao ao campeao —
# usada para qualquer pais: posicao -> fracao do premio do campeao.
DIVISION1_PRIZE_RATIO_BY_POSITION = {
    1: 1.000, 2: 0.933, 3: 0.778, 4: 0.711, 5: 0.667, 6: 0.622, 7: 0.556,
    8: 0.511, 9: 0.467, 10: 0.444, 11: 0.422, 12: 0.400, 13: 0.333,
    14: 0.289, 15: 0.267, 16: 0.222,
}

# Brasil, divisao 2: mesma forma de hoje (pool ponderado 2º-16º), so /6.
BRASIL_SERIE_B_CHAMPION_PRIZE = 666_667       # 4.000.000 BRL / 6
BRASIL_SERIE_B_REMAINING_POOL = 500_000       # 3.000.000 BRL / 6


def serie_b_prize_by_position(position: int, country: str = "Brasil") -> int:
    if country != "Brasil":
        champion = CHAMPION_PRIZE_BY_COUNTRY.get(country, CHAMPION_PRIZE_BY_COUNTRY[DEFAULT_COUNTRY]) * TV_UPFRONT_DIV2_RATIO
        ratio = DIVISION1_PRIZE_RATIO_BY_POSITION.get(position, 0.0)
        return int(round(champion * ratio / 1_000) * 1_000)

    if position == 1:
        return BRASIL_SERIE_B_CHAMPION_PRIZE
    if position >= 17:
        return 0

    weights = {pos: 17 - pos for pos in range(2, 17)}
    weight_sum = sum(weights.values())
    prizes = {
        pos: int(round((BRASIL_SERIE_B_REMAINING_POOL * weight / weight_sum) / 1_000) * 1_000)
        for pos, weight in weights.items()
    }
    prizes[16] += BRASIL_SERIE_B_REMAINING_POOL - sum(prizes.values())
    return max(0, prizes.get(position, 0))


def prize_amount_for_position(division: int, position: int, country: str = "Brasil") -> int:
    if position <= 0:
        return 0
    champion = CHAMPION_PRIZE_BY_COUNTRY.get(country, CHAMPION_PRIZE_BY_COUNTRY[DEFAULT_COUNTRY])
    if division == 1:
        ratio = DIVISION1_PRIZE_RATIO_BY_POSITION.get(position, 0.0)
        return int(round(champion * ratio / 1_000) * 1_000)
    if division == 2:
        return serie_b_prize_by_position(position, country)
    return 0


async def award_tv_upfront(league: League) -> list[dict]:
    country = league.country or DEFAULT_COUNTRY
    division = int(league.division or 0)
    if division == 1:
        amount = TV_UPFRONT_BY_COUNTRY_DIV1.get(country, TV_UPFRONT_BY_COUNTRY_DIV1[DEFAULT_COUNTRY])
    elif division == 2:
        if country == "Brasil":
            amount = TV_UPFRONT_DIV2_BRASIL
        else:
            div1 = TV_UPFRONT_BY_COUNTRY_DIV1.get(country, TV_UPFRONT_BY_COUNTRY_DIV1[DEFAULT_COUNTRY])
            amount = round(div1 * TV_UPFRONT_DIV2_RATIO)
    else:
        amount = 0
    if amount <= 0:
        return []

    from services.transfer_service import _game_date  # import tardio evita ciclo de import

    awarded = []
    now = await _game_date(league.world_id)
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
    from services.transfer_service import _game_date  # import tardio evita ciclo de import

    rows = await Standings.find(Standings.league_id == str(league.id), Standings.world_id == league.world_id).to_list()
    rows.sort(key=lambda s: (s.position or 999, -s.points, -s.goal_difference, -s.goals_for, s.team_name))
    awarded = []
    now = await _game_date(league.world_id)

    for index, row in enumerate(rows, start=1):
        position = row.position or index
        amount = prize_amount_for_position(int(league.division or 0), position, league.country or DEFAULT_COUNTRY)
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
