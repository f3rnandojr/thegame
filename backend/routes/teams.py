from fastapi import APIRouter, HTTPException, Query
from typing import Optional
from pydantic import BaseModel
from datetime import datetime
from models.team        import Team, TransferProfile
from models.player      import Player, PlayerAttributes, Position, TacticalRole, PlayerStatus
from models.coach       import Coach, CoachAttributes, PlayStyle, Formation, AttackingFocus
from models.nationality import Nationality
from models.transaction import Transaction
from models.stadium     import Stadium
from models.league      import League
from models.standings   import Standings
from utils.tactics      import detect_formation, players_from_ids, sort_players_for_formation
from engine.growth_engine import calc_market_value, calc_overall
from engine.position_templates import get_position_salary_template, get_position_template
from services.world_scope import get_in_world
from services.manager_service import season_goal

router = APIRouter(prefix="/teams", tags=["teams"])

@router.get("/nationalities")
async def list_nationalities():
    nats = await Nationality.find_all().to_list()
    nats.sort(key=lambda n: n.name)
    return [{"name": n.name, "code": n.code, "flag_url": n.flag_url} for n in nats]


@router.get("/")
async def list_teams(world_id: Optional[str] = Query(None)):
    teams = await Team.find(Team.world_id == (world_id or "legacy")).to_list()
    result = []
    for team in teams:
        coach = await get_in_world(Coach, team.coach_id, team.world_id) if team.coach_id else None
        result.append({
            "_id":        str(team.id),
            "name":       team.name,
            "logo_url":   team.logo_url,
            "country":    team.country,
            "division":   team.division,
            "season_goal": season_goal(team.division, team.prestige),
            "board_confidence": team.board_confidence,
            "fan_confidence": team.fan_confidence,
            "transfer_profile": team.transfer_profile.dict() if team.transfer_profile else None,
            "formation":  team.current_formation or (coach.preferred_formation if coach else None),
            "current_formation": team.current_formation,
            "coach":      {"name": coach.name, "preferred_formation": coach.preferred_formation,
                           "play_style": coach.play_style,
                           "reputation": coach.reputation,
                           "attacking_focus": getattr(coach, "attacking_focus", None) or "mixed"} if coach else None,
        })
    return result

@router.get("/{team_id}")
async def get_team(team_id: str, world_id: str = Query("legacy")):
    team = await get_in_world(Team, team_id, world_id)
    if not team:
        raise HTTPException(404, "Time não encontrado")
    coach = await get_in_world(Coach, team.coach_id, world_id) if team.coach_id else None
    return {
        "_id":         str(team.id),
        "name":        team.name,
        "logo_url":    team.logo_url,
        "country":     team.country,
        "division":    team.division,
        "season_goal": season_goal(team.division, team.prestige),
        "board_confidence": team.board_confidence,
        "fan_confidence": team.fan_confidence,
        "transfer_profile": team.transfer_profile.dict() if team.transfer_profile else None,
        "coach_id":    team.coach_id,
        "coach":       coach.dict() if coach else None,
        "current_formation": team.current_formation,
        "starter_ids": team.starter_ids,
        "bench_ids":   team.bench_ids,
    }

def get_suspension_reason(player: Player, round_number: Optional[int]) -> Optional[str]:
    if not round_number or player.suspended_until_round < round_number:
        return None

    reason = player.suspension_reason
    if reason == "amarelos":
        return "Suspenso por acumulo de amarelos"
    if reason == "vermelho_direto":
        return "Suspenso por cartao vermelho direto"
    return "Suspenso por cartao vermelho"


def get_injury_reason(player: Player) -> Optional[str]:
    if not getattr(player, "is_injured", False):
        return None
    rounds = int(getattr(player, "injury_rounds_left", 0) or 0)
    return f"Lesionado - {rounds} rodada{'s' if rounds != 1 else ''} no DM"


async def ensure_jersey_numbers(team: Team):
    roster_ids = list(dict.fromkeys([*(team.starter_ids or []), *(team.bench_ids or [])]))
    used_numbers = set()
    next_number = 1

    for player_id in roster_ids:
        player = await get_in_world(Player, player_id, team.world_id)
        if not player:
            continue
        if player.jersey_number and player.jersey_number not in used_numbers:
            used_numbers.add(player.jersey_number)
            continue

        while next_number in used_numbers:
            next_number += 1
        player.jersey_number = next_number
        used_numbers.add(next_number)
        next_number += 1
        await player.replace()


async def reconcile_team_roster(team: Team) -> Team:
    roster_ids = list(dict.fromkeys([*(team.starter_ids or []), *(team.bench_ids or [])]))
    roster_set = set(roster_ids)
    contracted = await Player.find(Player.team_id == str(team.id), Player.world_id == team.world_id).to_list()
    missing_ids = [str(player.id) for player in contracted if str(player.id) not in roster_set]
    if missing_ids:
        team.bench_ids = list(dict.fromkeys([*(team.bench_ids or []), *missing_ids]))
        await team.replace()
    return team


async def serialize_roster_player(p: Player, is_starter: bool, unavailable_reason: Optional[str] = None):
    owner_team_name = ""
    if p.owner_team_id:
        owner_team = await get_in_world(Team, p.owner_team_id, p.world_id)
        owner_team_name = owner_team.name if owner_team else ""

    market_value = int(getattr(p, "market_value", 0) or 0)
    previous_market_value = int(getattr(p, "market_value_previous", 0) or 0)
    if previous_market_value <= 0:
        previous_market_value = market_value
    if market_value > previous_market_value:
        market_value_trend = "up"
    elif market_value < previous_market_value:
        market_value_trend = "down"
    else:
        market_value_trend = "stable"
    morale = max(0, min(100, round(float(getattr(p, "moral", 6.5) or 6.5) * 10)))
    if morale >= 80:
        morale_status = "Excelente"
    elif morale >= 65:
        morale_status = "Boa"
    elif morale >= 45:
        morale_status = "Normal"
    elif morale >= 30:
        morale_status = "Ruim"
    else:
        morale_status = "Pessima"

    data = {
        "_id": str(p.id), "name": p.name, "position": p.position,
        "nationality": p.nationality,
        "nationality_code": p.nationality_code,
        "jersey_number": p.jersey_number,
        "tactical_role": p.tactical_role, "age": p.age,
        "attributes": p.attributes.dict(), "is_starter": is_starter,
        "overall": p.overall, "potential": p.potential, "market_value": market_value,
        "market_value_previous": previous_market_value,
        "market_value_trend": market_value_trend,
        "morale": morale,
        "morale_status": morale_status,
        "training_regimen": p.training_regimen,
        "stamina": p.stamina,
        "is_injured": p.is_injured,
        "injury_rounds_left": p.injury_rounds_left,
        "monthly_matches": p.monthly_matches,
        "monthly_rating": p.monthly_rating,
        "available": unavailable_reason is None,
        "status": p.status.value if hasattr(p.status, "value") else p.status,
        "salary": p.salary,
        "contract_end": p.contract_end.isoformat() if p.contract_end else None,
        "owner_team_id": p.owner_team_id,
        "loan_from_team_name": owner_team_name,
        "loan_end": p.loan_end.isoformat() if p.loan_end else None,
        "listed_for_loan": p.listed_for_loan,
        "listed_for_transfer": p.listed_for_transfer,
        "signing_bonus_monthly": getattr(p, "signing_bonus_monthly", 0),
        "signing_bonus_months": getattr(p, "signing_bonus_months", 0),
    }
    if unavailable_reason:
        data["unavailable_reason"] = unavailable_reason
    return data


def promote_bench_to_complete_starters(starters: list[dict], bench: list[dict], missing_positions: list[str], target_size: int = 11):
    while len(starters) < target_size and bench:
        promote_index = 0
        if missing_positions:
            promote_index = next(
                (idx for idx, p in enumerate(bench) if str(p["position"]) in missing_positions),
                0,
            )
            missing_positions.pop(0)
        promoted = bench.pop(promote_index)
        promoted["is_starter"] = True
        starters.append(promoted)
    return starters, bench


@router.get("/{team_id}/players")
async def get_team_players(team_id: str, league_id: Optional[str] = None, round_number: Optional[int] = None, world_id: str = Query("legacy")):
    team = await get_in_world(Team, team_id, world_id)
    if not team:
        raise HTTPException(404, "Time não encontrado")

    team = await reconcile_team_roster(team)
    await ensure_jersey_numbers(team)

    starters = []
    unavailable = []
    missing_starter_positions = []
    for pid in team.starter_ids:
        p = await get_in_world(Player, pid, world_id)
        if p:
            suspension_reason = get_suspension_reason(p, round_number) or get_injury_reason(p)
            if suspension_reason:
                unavailable.append(await serialize_roster_player(p, True, "Suspenso por cartão vermelho"))
                unavailable[-1]["unavailable_reason"] = suspension_reason
                missing_starter_positions.append(str(p.position))
            else:
                starters.append(await serialize_roster_player(p, True))

    bench = []
    for pid in team.bench_ids:
        p = await get_in_world(Player, pid, world_id)
        if p:
            suspension_reason = get_suspension_reason(p, round_number) or get_injury_reason(p)
            if suspension_reason:
                unavailable.append(await serialize_roster_player(p, False, "Suspenso por cartão vermelho"))
                unavailable[-1]["unavailable_reason"] = suspension_reason
            else:
                bench.append(await serialize_roster_player(p, False))

    starters, bench = promote_bench_to_complete_starters(starters, bench, missing_starter_positions)
    return {"starters": starters, "bench": bench, "unavailable": unavailable, "tactical_positions": team.tactical_positions or {}}


# ── create-full ────────────────────────────────────────────────────────────────

_PLAYER_ATTR_FIELDS = {
    'pace','passing','dribbling','shooting','defending','tackling',
    'aerial','physical','stamina','composure','positioning',
    'reflexes','handling','distribution',
}


def _calc_market_value(overall: int, age: int, potential: int = 0) -> int:
    return calc_market_value(overall, age, potential)


class _PlayerInput(BaseModel):
    name:             str
    age:              int
    nationality:      str
    nationality_code: str = ""
    position:         str
    tactical_role:    Optional[str] = None
    is_starter:       bool = True
    attributes:       dict = {}
    aerial_threat:    str = "normal"
    injury_proneness: int = 5
    moral:            float = 6.5


class _CoachInput(BaseModel):
    name:               str
    nationality:        str
    nationality_code:   str = ""
    play_style:         str
    preferred_formation: str
    pressing:           int = 50
    attacking_line:     int = 50
    tempo:              int = 50
    width:              int = 50
    set_pieces:         int = 50
    man_management:     int = 50
    marking_style:      str = "normal"
    game_management:    str = "balanced"
    attacking_focus:    str = "mixed"


class _TeamInput(BaseModel):
    name:     str
    country:  Optional[str] = None
    division: Optional[int] = None


class CreateFullRequest(BaseModel):
    world_id: str = "legacy"
    team_data:    _TeamInput
    coach_data:   _CoachInput
    players_data: list[_PlayerInput]


@router.post("/create-full")
async def create_full_team(req: CreateFullRequest):
    coach = Coach(
        world_id=req.world_id,
        name=req.coach_data.name,
        nationality=req.coach_data.nationality,
        nationality_code=req.coach_data.nationality_code,
        play_style=req.coach_data.play_style,
        preferred_formation=req.coach_data.preferred_formation,
        attributes=CoachAttributes(
            pressing=req.coach_data.pressing,
            attacking_line=req.coach_data.attacking_line,
            tempo=req.coach_data.tempo,
            width=req.coach_data.width,
            set_pieces=req.coach_data.set_pieces,
        ),
        man_management=req.coach_data.man_management,
        marking_style=req.coach_data.marking_style,
        game_management=req.coach_data.game_management,
        attacking_focus=AttackingFocus(req.coach_data.attacking_focus),
    )
    await coach.insert()

    team = Team(
        world_id=req.world_id,
        name=req.team_data.name,
        coach_id=str(coach.id),
        country=req.team_data.country,
        division=req.team_data.division,
        starter_ids=[],
        bench_ids=[],
    )
    await team.insert()

    starter_ids, bench_ids = [], []
    for pd in req.players_data:
        attrs_raw = {k: v for k, v in pd.attributes.items() if k in _PLAYER_ATTR_FIELDS}
        p_attrs = PlayerAttributes(**attrs_raw)

        p = Player(
            world_id=req.world_id,
            name=pd.name,
            age=pd.age,
            nationality=pd.nationality,
            nationality_code=pd.nationality_code,
            position=pd.position,
            jersey_number=len(starter_ids) + len(bench_ids) + 1,
            tactical_role=pd.tactical_role,
            team_id=str(team.id),
            attributes=p_attrs,
            aerial_threat=pd.aerial_threat,
            injury_proneness=pd.injury_proneness,
            moral=pd.moral,
        )
        await p.insert()
        p.overall      = calc_overall(pd.position, pd.attributes)
        p.market_value = _calc_market_value(p.overall, pd.age, int(getattr(pd, 'potential', 0) or 0))
        await p.save()

        if pd.is_starter:
            starter_ids.append(str(p.id))
        else:
            bench_ids.append(str(p.id))

    team.starter_ids = starter_ids
    team.bench_ids   = bench_ids
    await team.replace()

    return {"team_id": str(team.id), "coach_id": str(coach.id)}


# ── PUT /teams/{team_id} ───────────────────────────────────────────────────────

class _TeamUpdate(BaseModel):
    name:        Optional[str]       = None
    country:     Optional[str]       = None
    division:    Optional[int]       = None
    logo_url:    Optional[str]       = None
    transfer_profile: Optional[dict] = None
    starter_ids: Optional[list[str]] = None
    bench_ids:   Optional[list[str]] = None
    tactical_positions: Optional[dict[str, str]] = None


@router.put("/{team_id}")
async def update_team(team_id: str, req: _TeamUpdate, world_id: str = Query("legacy")):
    team = await get_in_world(Team, team_id, world_id)
    if not team:
        raise HTTPException(404, "Time não encontrado")
    original_roster_ids = set([*(team.starter_ids or []), *(team.bench_ids or [])])
    if req.name        is not None: team.name        = req.name
    if req.country     is not None: team.country     = req.country
    if req.division    is not None: team.division    = req.division
    if req.logo_url    is not None: team.logo_url    = req.logo_url
    if req.transfer_profile is not None:
        current = team.transfer_profile.dict() if team.transfer_profile else {}
        current.update(req.transfer_profile)
        if not team.transfer_profile:
            team.transfer_profile = TransferProfile()
        team.transfer_profile.philosophy = current.get("philosophy") or "balanced"
        team.transfer_profile.preferred_market = current.get("preferred_market") or ["domestic", "latam"]
    if req.starter_ids is not None:
        starters = [p for p in await players_from_ids(req.starter_ids) if p.world_id == world_id and p.team_id == str(team.id)]
        valid_starter_ids = {str(p.id) for p in starters}
        team.starter_ids = [str(pid) for pid in req.starter_ids if str(pid) in valid_starter_ids]
    if req.bench_ids is not None:
        requested_ids = set([*(req.starter_ids or team.starter_ids), *req.bench_ids])
        contracted = await Player.find(Player.team_id == str(team.id), Player.world_id == world_id).to_list()
        preserve_ids = [
            str(player.id)
            for player in contracted
            if str(player.id) not in requested_ids and str(player.id) in original_roster_ids
        ]
        team.bench_ids = list(dict.fromkeys([*req.bench_ids, *preserve_ids]))
    if req.tactical_positions is not None:
        valid_positions = {p.value for p in Position}
        roster_ids = set([*(req.starter_ids or team.starter_ids), *(req.bench_ids or team.bench_ids)])
        team.tactical_positions = {
            pid: pos for pid, pos in req.tactical_positions.items()
            if pos in valid_positions and pid in roster_ids
        }
    await team.replace()
    return {"ok": True, "current_formation": team.current_formation}


@router.delete("/{team_id}")
async def delete_team(team_id: str, world_id: str = Query("legacy")):
    team = await get_in_world(Team, team_id, world_id)
    if not team:
        raise HTTPException(404, "Time não encontrado")

    await Player.find(Player.team_id == team_id, Player.world_id == world_id).delete()
    if team.stadium_id:
        stadium = await get_in_world(Stadium, team.stadium_id, world_id)
        if stadium:
            await stadium.delete()

    leagues = await League.find(League.world_id == world_id, League.teams == team_id).to_list()
    for league in leagues:
        league.teams = [tid for tid in league.teams if tid != team_id]
        await league.replace()
        await Standings.find(Standings.league_id == str(league.id), Standings.team_id == team_id).delete()

    await team.delete()
    return {"ok": True}


# ── /players router ────────────────────────────────────────────────────────────

player_router = APIRouter(prefix="/players", tags=["players"])


class _RenewContractRequest(BaseModel):
    team_id: str
    salary: int
    years: int = 1


class _TerminateContractRequest(BaseModel):
    team_id: str


def _remove_roster_id(team: Team, player_id: str):
    team.starter_ids = [pid for pid in (team.starter_ids or []) if pid != player_id]
    team.bench_ids = [pid for pid in (team.bench_ids or []) if pid != player_id]


def _months_until(end_date: Optional[datetime]) -> int:
    if not end_date:
        return 0
    now = datetime.utcnow()
    if end_date <= now:
        return 0
    return max(1, (end_date.year - now.year) * 12 + end_date.month - now.month)


def _contract_end_for_years(years: int) -> datetime:
    safe_years = max(1, min(5, int(years or 1)))
    return datetime(datetime.utcnow().year + safe_years, 12, 31)


@player_router.post("/{player_id}/renew")
async def renew_player_contract(player_id: str, req: _RenewContractRequest, world_id: str = Query("legacy")):
    player = await get_in_world(Player, player_id, world_id)
    if not player:
        raise HTTPException(404, "Jogador nao encontrado")
    team = await get_in_world(Team, req.team_id, world_id)
    if not team:
        raise HTTPException(404, "Time nao encontrado")

    player_id_str = str(player.id)
    if player.team_id != str(team.id):
        raise HTTPException(400, "Jogador nao pertence ao elenco informado")

    years = max(1, min(5, int(req.years or 1)))
    offered_salary = max(0, int(req.salary or 0))

    min_salary = max(int((player.market_value or 0) / 1800), 15000)
    if offered_salary < min_salary:
        raise HTTPException(
            400,
            f"Valor abaixo do minimo. {player.name} exige ao menos R$ {min_salary:,.0f}/mês.",
        )

    player.salary = offered_salary

    if player.status == PlayerStatus.EMPRESTADO and player.owner_team_id:
        player.loan_end = _contract_end_for_years(years)
        message = f"Emprestimo de {player.name} renovado ate {player.loan_end.date().isoformat()}."
        category = "loan_renewal"
    else:
        player.contract_end = _contract_end_for_years(years)
        player.status = PlayerStatus.CONTRATADO
        message = f"Contrato de {player.name} renovado ate {player.contract_end.date().isoformat()}."
        category = "contract_renewal"

    await player.replace()
    await Transaction(
        world_id=world_id,
        team_id=str(team.id),
        team_name=team.name,
        type="debit",
        category=category,
        description=message,
        amount=0,
        date=datetime.utcnow(),
        reference_id=player_id_str,
        reference_type="player",
    ).insert()
    return {
        "status": "SUCCESS",
        "message": message,
        "player_id": player_id_str,
        "salary": player.salary,
        "contract_end": player.contract_end.isoformat() if player.contract_end else None,
        "loan_end": player.loan_end.isoformat() if player.loan_end else None,
    }


@player_router.post("/{player_id}/terminate")
async def terminate_player_contract(player_id: str, req: _TerminateContractRequest, world_id: str = Query("legacy")):
    player = await get_in_world(Player, player_id, world_id)
    if not player:
        raise HTTPException(404, "Jogador nao encontrado")
    team = await get_in_world(Team, req.team_id, world_id)
    if not team:
        raise HTTPException(404, "Time nao encontrado")
    if player.team_id != str(team.id):
        raise HTTPException(400, "Jogador nao pertence ao elenco informado")

    player_id_str = str(player.id)
    now = datetime.utcnow()
    penalty = 0
    description = f"Rescisao de contrato: {player.name}"

    _remove_roster_id(team, player_id_str)

    if player.status == PlayerStatus.EMPRESTADO and player.owner_team_id:
        owner_team_id = player.owner_team_id
        player.team_id = owner_team_id
        player.owner_team_id = None
        player.loan_end = None
        player.status = PlayerStatus.CONTRATADO
        owner = await get_in_world(Team, owner_team_id, world_id)
        if owner and player_id_str not in owner.starter_ids and player_id_str not in owner.bench_ids:
            owner.bench_ids.append(player_id_str)
            await owner.replace()
        description = f"Encerramento de emprestimo: {player.name}"
    else:
        penalty = round(_months_until(player.contract_end) * int(player.salary or 0) * 4 * 0.5)
        team.finances.balance -= penalty
        player.team_id = None
        player.owner_team_id = None
        player.loan_end = None
        player.status = PlayerStatus.LIVRE
        description = f"Rescisao de contrato: {player.name} - multa"

    await team.replace()
    await player.replace()
    await Transaction(
        world_id=world_id,
        team_id=str(team.id),
        team_name=team.name,
        type="debit",
        category="contract_termination",
        description=description,
        amount=-penalty,
        date=now,
        reference_id=player_id_str,
        reference_type="player",
    ).insert()

    return {
        "status": "SUCCESS",
        "message": description,
        "player_id": player_id_str,
        "penalty": penalty,
        "player_team_id": player.team_id,
        "team_balance": team.finances.balance,
    }


@player_router.get("/position-template/{position}")
async def player_position_template(position: str, role: Optional[str] = None):
    normalized_role = role.lower() if role else None
    attrs = get_position_template(position.upper(), normalized_role)
    if attrs is None:
        raise HTTPException(404, f"Posição '{position}' não reconhecida.")
    return {
        "position": position.upper(),
        "role": normalized_role,
        "attributes": attrs,
        "salary": get_position_salary_template(position.upper(), normalized_role) or 0,
    }


@player_router.get("/{player_id}")
async def get_player(player_id: str, world_id: str = Query("legacy")):
    p = await get_in_world(Player, player_id, world_id)
    if not p:
        raise HTTPException(404, "Jogador não encontrado")
    return {
        "_id":              str(p.id),
        "name":             p.name,
        "age":              p.age,
        "nationality":      p.nationality,
        "nationality_code": p.nationality_code,
        "position":         p.position,
        "tactical_role":    p.tactical_role,
        "aerial_threat":    p.aerial_threat,
        "injury_proneness": p.injury_proneness,
        "salary":           p.salary,
        "contract_end":     p.contract_end.date().isoformat() if p.contract_end else "",
        "moral":            p.moral,
        "attributes":       p.attributes.dict(),
        "overall":          p.overall,
        "market_value":     p.market_value,
    }


class _PlayerUpdate(BaseModel):
    name:             Optional[str]   = None
    age:              Optional[int]   = None
    nationality:      Optional[str]   = None
    nationality_code: Optional[str]   = None
    position:         Optional[str]   = None
    tactical_role:    Optional[str]   = None
    aerial_threat:    Optional[str]   = None
    injury_proneness: Optional[int]   = None
    salary:           Optional[int]   = None
    contract_end:     Optional[str]   = None
    moral:            Optional[float] = None
    attributes:       Optional[dict]  = None


@player_router.put("/{player_id}")
async def update_player(player_id: str, req: _PlayerUpdate, world_id: str = Query("legacy")):
    p = await get_in_world(Player, player_id, world_id)
    if not p:
        raise HTTPException(404, "Jogador não encontrado")
    if req.name             is not None: p.name             = req.name
    if req.age              is not None: p.age              = req.age
    if req.nationality      is not None: p.nationality      = req.nationality
    if req.nationality_code is not None: p.nationality_code = req.nationality_code
    if req.position         is not None: p.position         = Position(req.position)
    if req.tactical_role    is not None: p.tactical_role    = TacticalRole(req.tactical_role)
    if req.aerial_threat    is not None: p.aerial_threat    = req.aerial_threat
    if req.injury_proneness is not None: p.injury_proneness = req.injury_proneness
    if req.salary           is not None: p.salary           = req.salary
    if req.moral            is not None: p.moral            = req.moral
    if req.contract_end is not None:
        p.contract_end = datetime.strptime(req.contract_end, "%Y-%m-%d") if req.contract_end else None
    if req.attributes is not None:
        attrs_raw  = {k: v for k, v in req.attributes.items() if k in _PLAYER_ATTR_FIELDS}
        p.attributes   = PlayerAttributes(**attrs_raw)
        pos            = str(p.position.value if hasattr(p.position, "value") else p.position)
        p.overall      = calc_overall(pos, req.attributes)
        p.market_value = _calc_market_value(p.overall, p.age, int(getattr(p, 'potential', 0) or 0))
    await p.replace()
    return {"ok": True, "overall": p.overall, "market_value": p.market_value}


class _PlayerCreate(BaseModel):
    team_id:          str
    name:             str
    age:              int
    nationality:      str
    nationality_code: str   = ""
    position:         str
    tactical_role:    Optional[str] = None
    aerial_threat:    str   = "normal"
    injury_proneness: int   = 5
    salary:           int   = 0
    moral:            float = 6.5
    attributes:       dict  = {}


@player_router.post("/create")
async def create_player(req: _PlayerCreate, world_id: str = Query("legacy")):
    team = await get_in_world(Team, req.team_id, world_id)
    if not team:
        raise HTTPException(404, "Time não encontrado")
    attrs_raw = {k: v for k, v in req.attributes.items() if k in _PLAYER_ATTR_FIELDS}
    p = Player(
        world_id=world_id,
        name=req.name, age=req.age,
        nationality=req.nationality, nationality_code=req.nationality_code,
        position=req.position, tactical_role=req.tactical_role,
        team_id=req.team_id, attributes=PlayerAttributes(**attrs_raw),
        aerial_threat=req.aerial_threat, injury_proneness=req.injury_proneness,
        salary=max(0, int(req.salary or 0)),
        moral=req.moral,
    )
    await p.insert()
    p.overall      = calc_overall(req.position, req.attributes)
    p.market_value = _calc_market_value(p.overall, req.age, int(getattr(req, 'potential', 0) or 0))
    await p.save()
    team.bench_ids.append(str(p.id))
    await team.replace()
    return {"player_id": str(p.id), "overall": p.overall}


@player_router.post("/recalculate-market-values")
async def recalculate_all_market_values(world_id: str = Query("legacy")):
    players = await Player.find(Player.world_id == world_id).to_list()
    updated = 0
    for p in players:
        potential = int(getattr(p, 'potential', 0) or 0)
        new_value = calc_market_value(float(p.overall or 0), int(p.age or 25), potential)
        if p.market_value != new_value:
            p.market_value_previous = p.market_value or new_value
            p.market_value = new_value
            await p.replace()
            updated += 1
    return {"status": "ok", "total": len(players), "updated": updated}


# ── /coaches update router ─────────────────────────────────────────────────────

coach_update_router = APIRouter(prefix="/coaches", tags=["coaches"])


class _FreeCoachInput(_CoachInput):
    reputation: int = 50


@coach_update_router.post("/")
async def create_free_coach(req: _FreeCoachInput, world_id: str = Query("legacy")):
    coach = Coach(
        world_id=world_id,
        name=req.name,
        nationality=req.nationality,
        nationality_code=req.nationality_code,
        play_style=req.play_style,
        preferred_formation=req.preferred_formation,
        attributes=CoachAttributes(
            pressing=req.pressing,
            attacking_line=req.attacking_line,
            tempo=req.tempo,
            width=req.width,
            set_pieces=req.set_pieces,
        ),
        man_management=req.man_management,
        marking_style=req.marking_style,
        game_management=req.game_management,
        attacking_focus=AttackingFocus(req.attacking_focus),
        reputation=max(0, min(100, req.reputation)),
        available=True,
    )
    await coach.insert()
    return coach.dict()


class _CoachUpdate(BaseModel):
    name:                Optional[str] = None
    nationality:         Optional[str] = None
    nationality_code:    Optional[str] = None
    play_style:          Optional[str] = None
    preferred_formation: Optional[str] = None
    pressing:            Optional[int] = None
    attacking_line:      Optional[int] = None
    tempo:               Optional[int] = None
    width:               Optional[int] = None
    set_pieces:          Optional[int] = None
    man_management:      Optional[int] = None
    marking_style:       Optional[str] = None
    game_management:     Optional[str] = None
    attacking_focus:     Optional[str] = None


@coach_update_router.put("/{coach_id}")
async def update_coach(coach_id: str, req: _CoachUpdate, world_id: str = Query("legacy")):
    coach = await get_in_world(Coach, coach_id, world_id)
    if not coach:
        raise HTTPException(404, "Treinador não encontrado")
    if req.name                is not None: coach.name                = req.name
    if req.nationality         is not None: coach.nationality         = req.nationality
    if req.nationality_code    is not None: coach.nationality_code    = req.nationality_code
    if req.play_style          is not None: coach.play_style          = PlayStyle(req.play_style)
    if req.preferred_formation is not None: coach.preferred_formation = Formation(req.preferred_formation)
    if req.marking_style       is not None: coach.marking_style       = req.marking_style
    if req.game_management     is not None: coach.game_management     = req.game_management
    if req.attacking_focus     is not None: coach.attacking_focus     = AttackingFocus(req.attacking_focus)
    if req.pressing            is not None: coach.attributes.pressing       = req.pressing
    if req.attacking_line      is not None: coach.attributes.attacking_line = req.attacking_line
    if req.tempo               is not None: coach.attributes.tempo          = req.tempo
    if req.width               is not None: coach.attributes.width          = req.width
    if req.set_pieces          is not None: coach.attributes.set_pieces     = req.set_pieces
    if req.man_management      is not None: coach.man_management            = req.man_management
    await coach.replace()
    return {"ok": True}
