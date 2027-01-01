"""Folha semanal dos clubes europeus (jogadores + tecnico + staff + base).
Definido pelo pais do clube, nao pela moeda exibida. Player.salary continua
gravado como mensal em euro -- so a CADENCIA de cobranca muda."""

from __future__ import annotations

from datetime import datetime

from models.player import Player
from models.team import Team
from models.transaction import Transaction
from models.youth_academy import YouthAcademy
from services.europe_lab_service import EUROPE_COUNTRIES

# Salario mensal -> parcela semanal: 12 meses / 52 semanas no ano.
WEEKLY_WAGE_FACTOR = 12 / 52


def pays_wages_weekly(country: str | None) -> bool:
    return (country or "") in EUROPE_COUNTRIES


async def process_weekly_wages(world_id: str, game_now: datetime) -> list[dict]:
    """Roda toda segunda-feira do calendario do jogo (chamado de advance-day):
    debita salario mensal x 12/52 dos clubes europeus. Clubes sul-americanos
    nao sao tocados aqui -- continuam so no fechamento mensal."""
    from routes.finance_route import get_coach_salary, get_staff_salary

    teams = await Team.find(Team.world_id == world_id).to_list()
    processed = []
    for team in teams:
        if not pays_wages_weekly(team.country):
            continue

        current_team_id = str(team.id)
        players = await Player.find(Player.team_id == current_team_id, Player.world_id == world_id).to_list()
        player_expenses = sum(int(p.salary or 0) for p in players)
        coach_salary = get_coach_salary(team)
        staff_salary = get_staff_salary(coach_salary)
        academy = await YouthAcademy.find_one(YouthAcademy.team_id == current_team_id, YouthAcademy.world_id == world_id)
        academy_cost = academy.monthly_cost if academy else 0

        monthly_total = player_expenses + coach_salary + staff_salary + academy_cost
        weekly_amount = round(monthly_total * WEEKLY_WAGE_FACTOR)
        if weekly_amount <= 0:
            continue

        team.finances.balance -= weekly_amount
        team.is_in_debt = team.finances.balance < 0
        await team.replace()

        await Transaction(
            world_id=world_id,
            team_id=current_team_id,
            team_name=team.name,
            type="debit",
            category="weekly_wage",
            description=f"Folha semanal (Europa) - {weekly_amount:,}",
            amount=-weekly_amount,
            date=game_now,
            reference_type="weekly_wage",
        ).insert()

        processed.append({
            "team_id": current_team_id, "team_name": team.name,
            "amount": weekly_amount, "new_balance": team.finances.balance,
        })
    return processed
