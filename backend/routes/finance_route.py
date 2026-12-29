from datetime import datetime
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from models.sponsor        import Sponsor
from models.sponsorship    import Sponsorship
from models.transaction    import Transaction
from models.team           import Team
from models.stadium        import Stadium
from models.player         import Player, PlayerStatus
from models.league         import League
from models.standings      import Standings
from models.youth_academy  import YouthAcademy
from engine.growth_engine import process_monthly_growth
from services.world_scope import get_in_world

router = APIRouter(tags=["finance"])

FIXED_OPERATIONAL_COST = 0

TV_RIGHTS = {
    1: 208000,
    2: 65000,
}


async def get_tv_rights(team: Team) -> int:
    division = int(team.division or 2)
    base = TV_RIGHTS.get(division, 65000)
    current_team_id = str(team.id)
    league = await League.find_one({"teams": current_team_id, "world_id": team.world_id})
    if not league:
        return base
    total_teams = len(league.teams) or 20
    standing = await Standings.find_one(
        Standings.league_id == str(league.id),
        Standings.team_id == current_team_id,
        Standings.world_id == team.world_id,
    )
    position = (standing.position if standing and standing.position else total_teams // 2)
    bonus = (total_teams - position + 1) * 5000
    return base + bonus
DEFAULT_COACH_SALARY = 100000
STAFF_SALARY_RATE = 0.70
DEFAULT_COACH_SALARIES = {
    "Goiás": 180000,
    "Goias": 180000,
    "Atlético-GO": 160000,
    "Atletico-GO": 160000,
    "Vila Nova": 120000,
    "Fortaleza": 200000,
}


def serialize_stadium(stadium: Stadium):
    return {
        "_id": str(stadium.id),
        "name": stadium.name,
        "nickname": stadium.nickname,
        "team_id": stadium.team_id,
        "league_id": stadium.league_id,
        "city": stadium.city,
        "state": stadium.state,
        "country": stadium.country,
        "capacity": stadium.capacity,
        "sections": stadium.sections.dict(),
        "has_vip": stadium.has_vip,
        "has_skybox": stadium.has_skybox,
        "renovation_year": stadium.renovation_year,
    }


def sponsorship_monthly_value(sponsorship: Sponsorship) -> int:
    if sponsorship.payment_schedule == "monthly":
        return round(sponsorship.value_per_year / 12)
    return round(sponsorship.value_per_year / 12)


async def get_active_sponsorships_monthly(team_id: str, now: Optional[datetime] = None, world_id: str = "legacy") -> tuple[int, list[Sponsorship]]:
    current_date = now or datetime.utcnow()
    active_sponsorships = await Sponsorship.find(
        Sponsorship.team_id == team_id,
        Sponsorship.status == "active",
        Sponsorship.world_id == world_id,
    ).to_list()
    expired_sponsorships = [
        sponsorship
        for sponsorship in active_sponsorships
        if sponsorship.end_date < current_date
    ]
    for sponsorship in expired_sponsorships:
        sponsorship.status = "expired"
        await sponsorship.replace()

    active_sponsorships = [
        sponsorship
        for sponsorship in active_sponsorships
        if sponsorship.start_date <= current_date and sponsorship.end_date >= current_date
    ]
    return sum(sponsorship_monthly_value(s) for s in active_sponsorships), active_sponsorships


def get_coach_salary(team: Team) -> int:
    return int(team.coach_salary or DEFAULT_COACH_SALARIES.get(team.name, DEFAULT_COACH_SALARY))


def get_staff_salary(coach_salary: int) -> int:
    return round(coach_salary * STAFF_SALARY_RATE)


async def calculate_team_finance_snapshot(team: Team, now: Optional[datetime] = None) -> dict:
    current_team_id = str(team.id)
    players = await Player.find(Player.team_id == current_team_id, Player.world_id == team.world_id).to_list()
    player_expenses = sum(int(player.salary or 0) for player in players)
    signing_bonus_expenses = sum(int(getattr(player, "signing_bonus_monthly", 0) or 0) for player in players)
    coach_salary = get_coach_salary(team)
    staff_salary = get_staff_salary(coach_salary)
    academy = await YouthAcademy.find_one(YouthAcademy.team_id == current_team_id, YouthAcademy.world_id == team.world_id)
    academy_cost = academy.monthly_cost if academy else 0
    sponsorship_income, active_sponsorships = await get_active_sponsorships_monthly(current_team_id, now, team.world_id)
    expenses = player_expenses + signing_bonus_expenses + coach_salary + staff_salary + academy_cost + FIXED_OPERATIONAL_COST

    return {
        "income": sponsorship_income,
        "expenses": expenses,
        "net": sponsorship_income - expenses,
        "player_expenses": player_expenses,
        "signing_bonus_expenses": signing_bonus_expenses,
        "coach_salary": coach_salary,
        "staff_salary": staff_salary,
        "academy_cost": academy_cost,
        "sponsorship_ids": [str(s.id) for s in active_sponsorships],
    }


async def refresh_team_finance_snapshot(team: Team, now: Optional[datetime] = None, save: bool = True) -> dict:
    snapshot = await calculate_team_finance_snapshot(team, now)
    team.finances.monthly_income = snapshot["income"]
    team.finances.monthly_expenses = snapshot["expenses"]
    team.finances.monthly_balance = snapshot["net"]
    team.finances.wage_budget = snapshot["player_expenses"]
    team.finances.sponsorship_ids = snapshot["sponsorship_ids"]
    team.coach_salary = snapshot["coach_salary"]
    team.is_in_debt = team.finances.balance < 0
    if save:
        await team.replace()
    return snapshot


def calculate_stadium_revenue(stadium: Stadium) -> tuple[int, dict]:
    total = 0
    sections = {}
    for key, section in stadium.sections.dict().items():
        capacity = int(section.get("capacity") or 0)
        current_price = int(section.get("current_price") or 0)
        suggested_price = max(int(section.get("suggested_price") or current_price or 1), 1)
        price_pressure = current_price / suggested_price if suggested_price else 1
        occupancy_rate = max(0.45, min(1.0, 1.05 - ((price_pressure - 1) * 0.35)))
        occupied = round(capacity * occupancy_rate)
        revenue = occupied * current_price
        total += revenue
        sections[key] = {
            "capacity": capacity,
            "occupied": occupied,
            "occupancy_rate": round(occupancy_rate, 2),
            "price": current_price,
            "revenue": revenue,
        }
    return total, sections


async def get_current_home_match(team_id: str, league_id: Optional[str] = None, current_round: Optional[int] = None, world_id: str = "legacy"):
    league = await get_in_world(League, league_id, world_id) if league_id else None
    if not league:
        leagues = await League.find({"teams": team_id, "world_id": world_id}).to_list()
        league = leagues[0] if leagues else None
    if not league:
        return None, None

    if current_round is None:
        round_item = next((r for r in league.rounds if r.status != "played"), None)
    else:
        round_item = next((r for r in league.rounds if r.round_number == current_round), None)
    if not round_item:
        return league, None

    match = next((m for m in round_item.matches if m.home_team_id == team_id), None)
    return league, match


async def get_finance_current_date(team_id: str, league_id: Optional[str] = None, current_round: Optional[int] = None, world_id: str = "legacy") -> datetime:
    league, match = await get_current_home_match(team_id, league_id, current_round, world_id)
    if match:
        return match.scheduled_date
    if league and str(league.season)[:4].isdigit():
        return datetime(int(str(league.season)[:4]), 1, 1)
    return datetime.utcnow()


async def build_finance_summary(team_id: str, league_id: Optional[str] = None, current_round: Optional[int] = None, world_id: str = "legacy"):
    team = await get_in_world(Team, team_id, world_id)
    if not team:
        raise HTTPException(404, "Time nÃ£o encontrado")

    now = await get_finance_current_date(team_id, league_id, current_round, world_id)
    players = await Player.find(Player.team_id == team_id, Player.world_id == world_id).to_list()
    total_wages = sum(int(p.salary or 0) for p in players)
    signing_bonus_monthly = sum(int(getattr(p, "signing_bonus_monthly", 0) or 0) for p in players)

    sponsorship_income, active_sponsorships = await get_active_sponsorships_monthly(team_id, now, world_id)

    stadium = None
    if team.stadium_id:
        stadium = await get_in_world(Stadium, team.stadium_id, world_id)
    if not stadium:
        stadium = await Stadium.find_one(Stadium.team_id == team_id, Stadium.world_id == world_id)

    league, current_home_match = await get_current_home_match(team_id, league_id, current_round, world_id)
    stadium_revenue = 0
    stadium_breakdown = {}
    stadium_transaction_id = None
    match_reference = None
    if stadium and current_home_match:
        match_reference = current_home_match.match_id or f"{str(league.id)}:{current_home_match.home_team_id}:{current_home_match.away_team_id}:{current_home_match.scheduled_date.isoformat()}"
        existing_tx = await Transaction.find_one(
            Transaction.team_id == team_id,
            Transaction.category == "stadium_revenue",
            Transaction.reference_id == match_reference,
            Transaction.world_id == world_id,
        )
        if existing_tx:
            stadium_revenue = existing_tx.amount
            stadium_transaction_id = str(existing_tx.id)
        else:
            stadium_revenue, stadium_breakdown = calculate_stadium_revenue(stadium)
            if stadium_revenue:
                team.finances.balance += stadium_revenue
                tx = Transaction(
                    team_id=team_id,
                    team_name=team.name,
                    type="credit",
                    category="stadium_revenue",
                    description="Bilheteria da rodada",
                    amount=stadium_revenue,
                    date=now,
                    reference_id=match_reference,
                    reference_type="match",
                    world_id=world_id,
                )
                await tx.insert()
                stadium_transaction_id = str(tx.id)

    monthly_income = sponsorship_income + stadium_revenue
    coach_salary = get_coach_salary(team)
    staff_salary = get_staff_salary(coach_salary)
    total_staff_expenses = coach_salary + staff_salary
    monthly_expenses = total_wages + signing_bonus_monthly + total_staff_expenses + FIXED_OPERATIONAL_COST
    monthly_balance = monthly_income - monthly_expenses

    team.finances.monthly_income = monthly_income
    team.finances.monthly_expenses = monthly_expenses
    team.finances.monthly_balance = monthly_balance
    team.finances.wage_budget = total_wages
    team.finances.sponsorship_ids = [str(s.id) for s in active_sponsorships]
    team.coach_salary = coach_salary
    team.is_in_debt = team.finances.balance < 0
    await team.replace()

    return {
        "team_id": team_id,
        "team_name": team.name,
        "finances": team.finances.dict(),
        "summary": {
            "saldo": team.finances.balance,
            "receita_mensal": monthly_income,
            "despesa_mensal": monthly_expenses,
            "monthly_balance": monthly_balance,
            "sponsorship_income": sponsorship_income,
            "stadium_revenue_last_match": stadium_revenue,
            "player_wages": total_wages,
            "signing_bonus_monthly": signing_bonus_monthly,
            "coach_salary": coach_salary,
            "staff_salary": staff_salary,
            "staff_expenses": total_staff_expenses,
            "fixed_operational_cost": FIXED_OPERATIONAL_COST,
            "stadium_transaction_id": stadium_transaction_id,
            "match_reference": match_reference,
            "stadium_breakdown": stadium_breakdown,
        },
        "sponsorships": [
            {
                "_id": str(s.id),
                "sponsor_name": s.sponsor_name,
                "category": s.category,
                "value_per_year": s.value_per_year,
                "payment_schedule": s.payment_schedule,
                "start_date": s.start_date.isoformat(),
                "end_date": s.end_date.isoformat(),
                "status": s.status,
                "auto_renew": s.auto_renew,
            }
            for s in active_sponsorships
        ],
    }


# ── Sponsors ───────────────────────────────────────────────────────────────────

@router.get("/sponsors")
async def list_sponsors():
    sponsors = await Sponsor.find(Sponsor.active == True).to_list()
    return [
        {
            "_id":              str(s.id),
            "name":             s.name,
            "category":         s.category,
            "country":          s.country,
            "nationality_code": s.nationality_code,
            "budget_total":     s.budget_total,
            "budget_used":      s.budget_used,
            "budget_available": s.budget_total - s.budget_used,
            "prestige":         s.prestige,
            "logo_url":         s.logo_url,
        }
        for s in sponsors
    ]


@router.get("/sponsors/{sponsor_id}")
async def get_sponsor(sponsor_id: str):
    s = await Sponsor.get(sponsor_id)
    if not s:
        raise HTTPException(404, "Patrocinador não encontrado")
    return {
        "_id":              str(s.id),
        "name":             s.name,
        "category":         s.category,
        "country":          s.country,
        "nationality_code": s.nationality_code,
        "budget_total":     s.budget_total,
        "budget_used":      s.budget_used,
        "budget_available": s.budget_total - s.budget_used,
        "prestige":         s.prestige,
        "logo_url":         s.logo_url,
        "active":           s.active,
    }


# ── Sponsorships ───────────────────────────────────────────────────────────────

class CreateSponsorshipRequest(BaseModel):
    world_id: str = "legacy"
    sponsor_id:       str
    team_id:          str
    value_per_year:   int
    payment_schedule: str = "monthly"
    start_date:       datetime
    end_date:         datetime
    min_position:     Optional[int] = None
    min_division:     Optional[int] = None
    auto_renew:       bool = False
    renewal_value:    Optional[int] = None


@router.post("/sponsorships/create")
async def create_sponsorship(req: CreateSponsorshipRequest):
    sponsor = await Sponsor.get(req.sponsor_id)
    if not sponsor:
        raise HTTPException(404, "Patrocinador não encontrado")
    if not sponsor.active:
        raise HTTPException(400, "Patrocinador inativo")

    team = await get_in_world(Team, req.team_id, req.world_id)
    if not team:
        raise HTTPException(404, "Time não encontrado")

    cost = req.value_per_year
    committed = await Sponsorship.find(Sponsorship.sponsor_id == req.sponsor_id, Sponsorship.world_id == req.world_id, Sponsorship.status == "active").to_list()
    if sum(int(item.value_per_year or 0) for item in committed) + cost > sponsor.budget_total:
        raise HTTPException(400, "Orçamento do patrocinador insuficiente")

    sp = Sponsorship(
        world_id=req.world_id,
        sponsor_id=req.sponsor_id,
        sponsor_name=sponsor.name,
        team_id=req.team_id,
        team_name=team.name,
        category=sponsor.category,
        value_per_year=req.value_per_year,
        payment_schedule=req.payment_schedule,
        start_date=req.start_date,
        end_date=req.end_date,
        min_position=req.min_position,
        min_division=req.min_division,
        auto_renew=req.auto_renew,
        renewal_value=req.renewal_value,
        status="active",
    )
    await sp.insert()

    team.finances.sponsorship_ids.append(str(sp.id))
    team.finances.monthly_income += req.value_per_year // 12
    team.finances.monthly_balance = team.finances.monthly_income - team.finances.monthly_expenses
    await team.replace()

    return {"sponsorship_id": str(sp.id)}


# ── Team finances ──────────────────────────────────────────────────────────────

@router.get("/team/{team_id}")
async def get_team_finances(team_id: str, world_id: str = Query("legacy")):
    return await build_finance_summary(team_id, world_id=world_id)


@router.get("/summary")
async def get_finance_summary(
    team_id: str,
    league_id: Optional[str] = None,
    current_round: Optional[int] = None,
    world_id: str = Query("legacy"),
):
    return await build_finance_summary(team_id, league_id, current_round, world_id)


async def get_team_finances_legacy_unused(team_id: str):
    team = await Team.get(team_id)
    if not team:
        raise HTTPException(404, "Time não encontrado")

    active_sponsorships = await Sponsorship.find(
        Sponsorship.team_id == team_id,
        Sponsorship.status  == "active",
    ).to_list()

    return {
        "team_id":   team_id,
        "team_name": team.name,
        "finances":  team.finances.dict(),
        "sponsorships": [
            {
                "_id":            str(s.id),
                "sponsor_name":   s.sponsor_name,
                "category":       s.category,
                "value_per_year": s.value_per_year,
                "payment_schedule": s.payment_schedule,
                "start_date":     s.start_date.isoformat(),
                "end_date":       s.end_date.isoformat(),
                "status":         s.status,
                "auto_renew":     s.auto_renew,
            }
            for s in active_sponsorships
        ],
    }


@router.get("/team/{team_id}/stadium")
async def get_team_stadium(team_id: str, world_id: str = Query("legacy")):
    team = await get_in_world(Team, team_id, world_id)
    if not team:
        raise HTTPException(404, "Time nÃ£o encontrado")

    stadium = None
    if team.stadium_id:
        stadium = await get_in_world(Stadium, team.stadium_id, world_id)
    if not stadium:
        stadium = await Stadium.find_one(Stadium.team_id == team_id, Stadium.world_id == world_id)
    if not stadium:
        raise HTTPException(404, "EstÃ¡dio nÃ£o encontrado")

    return serialize_stadium(stadium)


class UpdateStadiumPricesRequest(BaseModel):
    arquibancada: Optional[int] = None
    cadeira:      Optional[int] = None
    camarote:     Optional[int] = None


@router.patch("/stadium/{stadium_id}/prices")
async def update_stadium_prices(stadium_id: str, req: UpdateStadiumPricesRequest, world_id: str = Query("legacy")):
    stadium = await get_in_world(Stadium, stadium_id, world_id)
    if not stadium:
        raise HTTPException(404, "EstÃ¡dio nÃ£o encontrado")

    for section_name in ["arquibancada", "cadeira", "camarote"]:
        value = getattr(req, section_name)
        if value is None:
            continue
        if value < 0:
            raise HTTPException(400, "PreÃ§o nÃ£o pode ser negativo")
        getattr(stadium.sections, section_name).current_price = value

    await stadium.replace()
    return serialize_stadium(stadium)


# ── Process month ──────────────────────────────────────────────────────────────

class ProcessMonthRequest(BaseModel):
    team_id: Optional[str] = None
    world_id: str = "legacy"


@router.post("/process-month")
async def process_month(req: Optional[ProcessMonthRequest] = None):
    now = datetime.utcnow()
    team_id = req.team_id if req else None
    world_id = req.world_id if req else "legacy"
    teams = [await get_in_world(Team, team_id, world_id)] if team_id else await Team.find(Team.world_id == world_id).to_list()
    teams = [team for team in teams if team]
    if team_id and not teams:
        raise HTTPException(404, "Time nao encontrado")

    processed = []
    for team in teams:
        current_team_id = str(team.id)
        players = await Player.find(Player.team_id == current_team_id, Player.world_id == world_id).to_list()
        snapshot = await refresh_team_finance_snapshot(team, now, save=False)
        income = snapshot["income"]
        expenses = snapshot["expenses"]
        net = snapshot["net"]
        player_expenses = snapshot["player_expenses"]
        signing_bonus_expenses = snapshot["signing_bonus_expenses"]
        coach_salary = snapshot["coach_salary"]
        staff_salary = snapshot["staff_salary"]
        staff_expenses = coach_salary + staff_salary
        academy_cost = snapshot["academy_cost"]
        tv_total = await get_tv_rights(team)

        team.finances.balance += net + tv_total
        team.is_in_debt = team.finances.balance < 0
        await team.replace()

        for player in players:
            months_left = int(getattr(player, "signing_bonus_months", 0) or 0)
            if months_left > 0:
                player.signing_bonus_months = months_left - 1
                if player.signing_bonus_months <= 0:
                    player.signing_bonus_monthly = 0
                await player.replace()

        tx = Transaction(
            world_id=world_id,
            team_id=current_team_id,
            team_name=team.name,
            type="credit" if net >= 0 else "debit",
            category="monthly_balance",
            description=(
                f"Fechamento mensal - receita {income:,} / "
                f"jogadores {player_expenses:,} / luvas {signing_bonus_expenses:,} / comissao tecnica {staff_expenses:,}"
                + (f" / base {academy_cost:,}" if academy_cost else "")
            ),
            amount=net,
            date=now,
            reference_type="monthly_finance",
        )
        await tx.insert()

        if tv_total > 0:
            tv_tx = Transaction(
                world_id=world_id,
                team_id=current_team_id,
                team_name=team.name,
                type="credit",
                category="tv_rights",
                description=f"Cota de TV - {now.strftime('%b/%Y')}",
                amount=tv_total,
                date=now,
                reference_type="monthly_finance",
            )
            await tv_tx.insert()

        processed.append({
            "team_id": current_team_id,
            "team_name": team.name,
            "income": income,
            "tv_rights": tv_total,
            "expenses": expenses,
            "player_expenses": player_expenses,
            "signing_bonus_expenses": signing_bonus_expenses,
            "coach_salary": coach_salary,
            "staff_salary": staff_salary,
            "staff_expenses": staff_expenses,
            "net": net,
            "new_balance": team.finances.balance,
            "is_in_debt": team.is_in_debt,
            "transaction_id": str(tx.id),
        })

    return {
        "status": "SUCCESS",
        "message": "Financas processadas considerando Treinador, Comissao e Jogadores!",
        "processed": processed,
        "growth": await process_monthly_growth(world_id),
    }

    summary = await build_finance_summary(req.team_id)
    team = await Team.get(req.team_id)
    if not team:
        raise HTTPException(404, "Time não encontrado")

    now = datetime.utcnow()

    income  = summary["summary"]["receita_mensal"]
    expenses = summary["summary"]["despesa_mensal"]
    net     = income - expenses

    team.finances.balance         += net
    team.finances.monthly_balance  = net
    await team.replace()

    tx = Transaction(
        team_id=req.team_id,
        team_name=team.name,
        type="credit" if net >= 0 else "debit",
        category="monthly_balance",
        description=f"Fechamento mensal — receita {income:,} / despesa {expenses:,}",
        amount=net,
        date=now,
    )
    await tx.insert()

    return {
        "team_id":       req.team_id,
        "income":        income,
        "expenses":      expenses,
        "net":           net,
        "new_balance":   team.finances.balance,
        "transaction_id": str(tx.id),
    }


# ── Transfer ───────────────────────────────────────────────────────────────────

def _player_min_prestige(overall: float) -> int:
    ovr = int(overall)
    if ovr >= 82: return 78
    if ovr >= 77: return 68
    if ovr >= 72: return 58
    if ovr >= 67: return 48
    if ovr >= 62: return 38
    return 25


def _check_prestige_compatibility(player: Player, to_team: Team) -> tuple[bool, str]:
    from datetime import timezone
    ovr   = float(player.overall or 0)
    age   = int(player.age or 25)
    moral = float(player.moral or 6.5)
    matches = int(player.monthly_matches or 0)
    salary  = int(player.salary or 0)
    dest_prestige = int(to_team.prestige or 50)

    # ── Exceção 1: veterano ─────────────────────────────────────────────
    if age > 32:
        return True, ""

    # ── Exceção 2: contrato expirando em ≤6 meses ───────────────────────
    if player.contract_end:
        now = datetime.utcnow()
        end = player.contract_end.replace(tzinfo=None) if player.contract_end.tzinfo else player.contract_end
        months_left = (end.year - now.year) * 12 + (end.month - now.month)
        if months_left <= 6:
            return True, ""

    # ── Prestige mínimo exigido pelo jogador ────────────────────────────
    min_prest = _player_min_prestige(ovr)

    # Exceção 3: jogador infeliz (moral < 6.0) → aceita prestige -30
    if moral < 6.0:
        min_prest = max(0, min_prest - 30)

    # Exceção 4: pouco minutagem (< 5 partidas no mês) → aceita prestige -20
    if matches < 5:
        min_prest = max(0, min_prest - 20)

    if dest_prestige < min_prest:
        return False, (
            f"{player.name} (OVR {int(ovr)}) exige um clube com prestígio mínimo {min_prest}. "
            f"{to_team.name} tem prestígio {dest_prestige}."
        )

    # ── Teto salarial por prestígio ─────────────────────────────────────
    salary_cap = dest_prestige * 1500
    if salary > salary_cap:
        return False, (
            f"Salário de {player.name} (R$ {salary:,}) excede o teto do {to_team.name} "
            f"(prestígio {dest_prestige} → teto R$ {salary_cap:,}/mês)."
        )

    return True, ""


class TransferRequest(BaseModel):
    world_id: str = "legacy"
    from_team_id: str
    to_team_id:   str
    player_id:    str
    amount:       int
    description:  str = ""


@router.post("/transfer")
async def process_transfer(req: TransferRequest):
    from_team = await get_in_world(Team, req.from_team_id, req.world_id)
    to_team = await get_in_world(Team, req.to_team_id, req.world_id)
    player = await get_in_world(Player, req.player_id, req.world_id)
    if not from_team:
        raise HTTPException(404, "Time de origem nao encontrado")
    if not to_team:
        raise HTTPException(404, "Time de destino nao encontrado")
    if not player:
        raise HTTPException(404, "Jogador nao encontrado")

    ok, reason = _check_prestige_compatibility(player, to_team)
    if not ok:
        raise HTTPException(400, reason)

    if to_team.finances.transfer_budget < req.amount:
        raise HTTPException(400, "Orcamento de transferencia insuficiente")
    if to_team.finances.balance < req.amount:
        raise HTTPException(400, "Saldo do time comprador insuficiente")

    now = datetime.utcnow()
    desc = req.description or f"Transferencia - {player.name}"

    to_team.finances.transfer_budget -= req.amount
    to_team.finances.balance -= req.amount
    from_team.finances.balance += req.amount

    from_team.starter_ids = [pid for pid in from_team.starter_ids if pid != req.player_id]
    from_team.bench_ids = [pid for pid in from_team.bench_ids if pid != req.player_id]
    if req.player_id not in to_team.starter_ids and req.player_id not in to_team.bench_ids:
        to_team.bench_ids.append(req.player_id)
    player.team_id = req.to_team_id
    player.status = PlayerStatus.CONTRATADO

    await from_team.replace()
    await to_team.replace()
    await player.replace()

    tx_out = Transaction(
        world_id=req.world_id,
        team_id=req.to_team_id, team_name=to_team.name,
        type="debit", category="transfer",
        description=desc, amount=-req.amount,
        date=now, reference_id=req.player_id, reference_type="player",
    )
    tx_in = Transaction(
        world_id=req.world_id,
        team_id=req.from_team_id, team_name=from_team.name,
        type="credit", category="transfer",
        description=desc, amount=req.amount,
        date=now, reference_id=req.player_id, reference_type="player",
    )
    await tx_out.insert()
    await tx_in.insert()

    return {
        "ok": True,
        "amount": req.amount,
        "player_team_id": player.team_id,
        "buyer_balance": to_team.finances.balance,
        "seller_balance": from_team.finances.balance,
        "tx_out": str(tx_out.id),
        "tx_in": str(tx_in.id),
    }


@router.post("/transfer-legacy")
async def process_transfer_legacy(req: TransferRequest):
    from_team = await get_in_world(Team, req.from_team_id, req.world_id)
    to_team   = await get_in_world(Team, req.to_team_id, req.world_id)
    if not from_team:
        raise HTTPException(404, "Time de origem não encontrado")
    if not to_team:
        raise HTTPException(404, "Time de destino não encontrado")
    if from_team.finances.transfer_budget < req.amount:
        raise HTTPException(400, "Transfer budget insuficiente")
    if to_team.finances.balance < req.amount:
        raise HTTPException(400, "Saldo do time comprador insuficiente")

    now = datetime.utcnow()
    desc = req.description or f"Transferência — jogador {req.player_id}"

    from_team.finances.transfer_budget -= req.amount
    from_team.finances.balance         -= req.amount
    await from_team.replace()

    to_team.finances.balance += req.amount
    await to_team.replace()

    tx_out = Transaction(
        world_id=req.world_id,
        team_id=req.from_team_id, team_name=from_team.name,
        type="debit", category="transfer",
        description=desc, amount=-req.amount,
        date=now, reference_id=req.player_id, reference_type="player",
    )
    tx_in = Transaction(
        world_id=req.world_id,
        team_id=req.to_team_id, team_name=to_team.name,
        type="credit", category="transfer",
        description=desc, amount=req.amount,
        date=now, reference_id=req.player_id, reference_type="player",
    )
    await tx_out.insert()
    await tx_in.insert()

    return {
        "ok": True,
        "amount": req.amount,
        "tx_out": str(tx_out.id),
        "tx_in":  str(tx_in.id),
    }


# ── Transactions ───────────────────────────────────────────────────────────────

@router.get("/team/{team_id}/transactions")
async def get_transactions(team_id: str, limit: int = 50, world_id: str = Query("legacy")):
    txs = await Transaction.find(
        Transaction.team_id == team_id, Transaction.world_id == world_id
    ).sort("-date").limit(limit).to_list()

    return [
        {
            "_id":            str(t.id),
            "type":           t.type,
            "category":       t.category,
            "description":    t.description,
            "amount":         t.amount,
            "date":           t.date.isoformat(),
            "reference_id":   t.reference_id,
            "reference_type": t.reference_type,
        }
        for t in txs
    ]


# ── Check contracts ────────────────────────────────────────────────────────────

class CheckContractsRequest(BaseModel):
    team_id: str
    world_id: str = "legacy"


@router.post("/check-contracts")
async def check_contracts(req: CheckContractsRequest):
    from models.player import Player

    team = await get_in_world(Team, req.team_id, req.world_id)
    if not team:
        raise HTTPException(404, "Time não encontrado")

    now      = datetime.utcnow()
    all_ids  = team.starter_ids + team.bench_ids
    expiring = []
    expired  = []

    for pid in all_ids:
        p = await get_in_world(Player, pid, req.world_id)
        if not p or not p.contract_end:
            continue
        days_left = (p.contract_end - now).days
        if days_left < 0:
            expired.append({"player_id": str(p.id), "name": p.name, "days_left": days_left})
        elif days_left <= 180:
            expiring.append({"player_id": str(p.id), "name": p.name, "days_left": days_left})

    return {
        "team_id":  req.team_id,
        "expired":  expired,
        "expiring": expiring,
        "checked":  len(all_ids),
    }
