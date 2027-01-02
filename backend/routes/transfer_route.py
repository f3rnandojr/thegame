import re
from datetime import datetime, timedelta
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from models.player import Player, PlayerStatus, Position
from models.team import Team
from models.league import League
from models.transaction import Transaction
from models.transfer_proposal import TransferProposal
from models.game_state import GameState
from services.world_scope import get_in_world

router = APIRouter()


class ProposalRequest(BaseModel):
    world_id: str = "legacy"
    player_id: str
    proposal_type: str
    user_team_id: str
    offered_value: Optional[int] = None
    offered_salary: Optional[int] = None
    offered_signing_bonus: Optional[int] = None
    contract_duration_years: Optional[int] = None
    league_id: Optional[str] = None


class ListedForLoanRequest(BaseModel):
    world_id: str = "legacy"
    listed: bool


class ListedForTransferRequest(BaseModel):
    world_id: str = "legacy"
    listed: bool


@router.get("/proposals")
async def list_proposals(world_id: str = "legacy", limit: int = 50):
    proposals = await TransferProposal.find(TransferProposal.world_id == world_id).sort([("created_at_day", -1), ("updated_at", -1)]).limit(min(limit, 50)).to_list()
    player_ids = {p.player_id for p in proposals if p.player_id}
    team_ids = {p.from_team_id for p in proposals if p.from_team_id} | {p.to_team_id for p in proposals if p.to_team_id}
    from bson import ObjectId
    player_oids = [ObjectId(pid) for pid in player_ids if ObjectId.is_valid(pid)]
    team_oids = [ObjectId(tid) for tid in team_ids if ObjectId.is_valid(tid)]
    players = {str(p.id): p for p in await Player.find({"_id": {"$in": player_oids}, "world_id": world_id}).to_list()} if player_oids else {}
    teams = {str(t.id): t for t in await Team.find({"_id": {"$in": team_oids}, "world_id": world_id}).to_list()} if team_oids else {}

    def team_name(team_id):
        team = teams.get(team_id) if team_id else None
        return team.name if team else ("Agente livre" if not team_id else "Clube")

    result = []
    for proposal in proposals:
        player = players.get(proposal.player_id)
        result.append({
            "_id": str(proposal.id),
            "player_id": proposal.player_id,
            "player_name": player.name if player else "Jogador",
            "from_team_id": proposal.from_team_id,
            "from_team_name": team_name(proposal.from_team_id),
            "to_team_id": proposal.to_team_id,
            "to_team_name": team_name(proposal.to_team_id),
            "offer_type": proposal.offer_type,
            "status": proposal.status,
            "offered_value": (proposal.offer_details or {}).get("offered_value", 0),
            "offered_salary": (proposal.offer_details or {}).get("offered_salary", 0),
            "created_at_day": proposal.created_at_day,
            "resolves_at_day": proposal.resolves_at_day,
        })
    return result


@router.get("/loan-window")
async def loan_window_status(world_id: str = "legacy", country: Optional[str] = None):
    from services.transfer_service import TransferService, _game_date, EUROPE_COUNTRIES
    is_europe = (country or "") in EUROPE_COUNTRIES
    current = await _game_date(world_id)
    is_open = TransferService._is_loan_window_open(current, is_europe)
    next_open = await TransferService.next_loan_window_open(world_id, is_europe)
    return {"open": is_open, "next_open": next_open.isoformat() if next_open else None}


@router.post("/players/{player_id}/listed-for-loan")
async def set_listed_for_loan(player_id: str, req: ListedForLoanRequest):
    player = await get_in_world(Player, player_id, req.world_id)
    if not player:
        raise HTTPException(404, "Jogador nao encontrado")
    if player.status != PlayerStatus.CONTRATADO or not player.team_id:
        raise HTTPException(400, "Jogador precisa estar contratado por um clube para ser listado")
    if player.owner_team_id:
        raise HTTPException(400, "Jogador ja emprestado nao pode ser listado")
    player.listed_for_loan = bool(req.listed)
    player.loan_listed_manual = bool(req.listed)
    await player.replace()
    return {"player_id": str(player.id), "listed_for_loan": player.listed_for_loan}


@router.post("/players/{player_id}/listed-for-transfer")
async def set_listed_for_transfer(player_id: str, req: ListedForTransferRequest):
    player = await get_in_world(Player, player_id, req.world_id)
    if not player:
        raise HTTPException(404, "Jogador nao encontrado")
    if player.status != PlayerStatus.CONTRATADO or not player.team_id:
        raise HTTPException(400, "Jogador precisa estar contratado por um clube para ser listado")
    if player.owner_team_id:
        raise HTTPException(400, "Jogador emprestado nao pode ser listado para venda")
    if req.listed and player.listed_for_loan:
        raise HTTPException(400, "Jogador ja esta listado para emprestimo")
    player.listed_for_transfer = bool(req.listed)
    player.transfer_listed_manual = bool(req.listed)
    await player.replace()
    return {"player_id": str(player.id), "listed_for_transfer": player.listed_for_transfer}


def _deal_key(tx: Transaction) -> tuple:
    # Compra/venda e emprestimo sempre inserem duas Transaction (debito do
    # comprador + credito do vendedor) com o mesmo reference_id (jogador) e a
    # mesma data -- agrupa as duas pernas aqui em vez de mostra-las como dois
    # negocios separados no historico.
    return (tx.category, tx.reference_id, tx.date.isoformat())


async def _serialize_transfer_transactions(query: dict, limit: int, league_team_ids=None, team_id_filter=None):
    # Busca mais registros que o limite final porque cada negocio de compra/
    # venda e emprestimo vira 2 linhas no banco (debito+credito) que serao
    # agrupadas em 1; filtros por liga/clube tambem reduzem a lista depois.
    txs = await Transaction.find(query).sort("-date").limit(max(limit * 3, 300)).to_list()

    deals = {}
    order = []
    for tx in txs:
        key = _deal_key(tx)
        if key not in deals:
            deals[key] = {"date": tx.date, "category": tx.category, "reference_id": tx.reference_id, "legs": []}
            order.append(key)
        deals[key]["legs"].append(tx)

    team_cache = {}
    player_cache = {}

    async def team_info(team_id):
        if not team_id:
            return "", "", ""
        if team_id not in team_cache:
            team = await get_in_world(Team, team_id, query["world_id"])
            team_cache[team_id] = (team.name, team.country or "", team.logo_url or "") if team else ("", "", "")
        return team_cache[team_id]

    result = []
    for key in order:
        deal = deals[key]
        legs = deal["legs"]
        debit = next((t for t in legs if t.type == "debit"), legs[0])
        credit = next((t for t in legs if t.type == "credit"), None)

        from_team_id = credit.team_id if credit else None
        to_team_id = debit.team_id
        if league_team_ids is not None and not ({from_team_id, to_team_id} & league_team_ids):
            continue
        if team_id_filter and team_id_filter not in (from_team_id, to_team_id):
            continue

        player_name = ""
        if deal["reference_id"]:
            if deal["reference_id"] not in player_cache:
                player_cache[deal["reference_id"]] = await get_in_world(Player, deal["reference_id"], query["world_id"])
            player = player_cache[deal["reference_id"]]
            if player:
                player_name = player.name

        from_team_name, from_team_country, from_team_logo = await team_info(from_team_id)
        to_team_name, to_team_country, to_team_logo = await team_info(to_team_id)

        fee = abs(int(debit.amount or 0))
        result.append({
            "_id": str(debit.id),
            "category": deal["category"],
            "date": deal["date"].isoformat(),
            "player_id": deal["reference_id"],
            "player_name": player_name,
            "from_team_id": from_team_id,
            "from_team_name": from_team_name,
            "from_team_country": from_team_country,
            "from_team_logo": from_team_logo,
            "to_team_id": to_team_id,
            "to_team_name": to_team_name,
            "to_team_country": to_team_country,
            "to_team_logo": to_team_logo,
            "fee": fee,
            "is_free": deal["category"] == "free_agent" and fee == 0,
            "is_loan": deal["category"] == "loan",
        })
        if len(result) >= limit:
            break
    return result


def _normalize_optional(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def _is_brazilian_team(team: Optional[Team]) -> bool:
    country = str(getattr(team, "country", "") or "").strip().lower()
    return country in {"brasil", "brazil", "br"}


def _salary_periods_per_year(team: Optional[Team]) -> int:
    return 12 if _is_brazilian_team(team) else 52


@router.get("/search")
async def search_players(
    position: Optional[str] = None,
    status: Optional[str] = None,
    overall_min: int = 0,
    overall_max: int = 99,
    name: Optional[str] = None,
    exclude_team_id: Optional[str] = None,
    world_id: str = Query("legacy"),
):
    position = _normalize_optional(position)
    status = _normalize_optional(status)
    name = _normalize_optional(name)
    exclude_team_id = _normalize_optional(exclude_team_id)

    overall_min = max(0, min(99, int(overall_min)))
    overall_max = max(0, min(99, int(overall_max)))
    if overall_min > overall_max:
        overall_min, overall_max = overall_max, overall_min

    query = {"world_id": world_id}
    query["is_retired"] = {"$ne": True}
    if position:
        position = position.upper()
        if position not in {p.value for p in Position}:
            raise HTTPException(status_code=400, detail="Posicao invalida")
        query["position"] = position
    if status:
        status = status.lower()
        if status == "disponivel_emprestimo":
            query["listed_for_loan"] = True
            query["owner_team_id"] = None
            query["status"] = PlayerStatus.CONTRATADO.value
        elif status == "a_venda":
            query["listed_for_transfer"] = True
            query["owner_team_id"] = None
            query["status"] = PlayerStatus.CONTRATADO.value
        elif status not in {s.value for s in PlayerStatus}:
            raise HTTPException(status_code=400, detail="Status invalido")
        else:
            query["status"] = status
    if name:
        query["name"] = {"$regex": re.escape(name), "$options": "i"}
    query["overall"] = {"$gte": overall_min, "$lte": overall_max}
    if exclude_team_id:
        query["team_id"] = {"$ne": exclude_team_id}

    players = await Player.find(query).sort("-overall", "name").to_list()

    from models.player_stats import PlayerStats
    player_ids = [str(p.id) for p in players]
    stats_by_player = {
        s.player_id: s
        for s in await PlayerStats.find({"player_id": {"$in": player_ids}, "world_id": world_id}).to_list()
    }

    team_cache: dict[str, Optional[Team]] = {}
    result = []
    for p in players:
        team_name = ""
        team_country = ""
        if p.team_id:
            if p.team_id not in team_cache:
                team = await get_in_world(Team, p.team_id, world_id)
                team_cache[p.team_id] = team
            team = team_cache[p.team_id]
            team_name = team.name if team else ""
            team_country = team.country if team else ""
        result.append({
            "id": str(p.id),
            "name": p.name,
            "age": p.age,
            "nationality": p.nationality,
            "nationality_code": p.nationality_code,
            "position": p.position.value if hasattr(p.position, "value") else p.position,
            "tactical_role": p.tactical_role,
            "overall": p.overall,
            "potential": p.potential,
            "market_value": p.market_value,
            "salary": p.salary,
            "contract_end": p.contract_end.isoformat() if p.contract_end else None,
            "status": p.status.value if hasattr(p.status, "value") else p.status,
            "team_id": p.team_id,
            "team_name": team_name,
            "team_country": team_country,
            "listed_for_loan": bool(p.listed_for_loan),
            "listed_for_transfer": bool(p.listed_for_transfer),
            "moral": p.moral,
            "minutes_played": (stats_by_player.get(str(p.id)).season_stats.minutes_played if stats_by_player.get(str(p.id)) else 0),
            "matches_played": (stats_by_player.get(str(p.id)).season_stats.matches_played if stats_by_player.get(str(p.id)) else 0),
            "goals": (stats_by_player.get(str(p.id)).season_stats.goals if stats_by_player.get(str(p.id)) else 0),
            "assists": (stats_by_player.get(str(p.id)).season_stats.assists if stats_by_player.get(str(p.id)) else 0),
            "rating_average": (stats_by_player.get(str(p.id)).season_stats.rating_average if stats_by_player.get(str(p.id)) else 0),
            "attributes": p.attributes.dict(),
        })

    return result


async def _repair_missing_loan_history(world_id: str = "legacy"):
    loan_transactions = await Transaction.find({"category": "loan", "world_id": world_id}).to_list()
    per_player = {}
    for tx in loan_transactions:
        if not tx.reference_id:
            continue
        per_player.setdefault(str(tx.reference_id), []).append(tx)

    for player_id, txs in per_player.items():
        player = await get_in_world(Player, player_id, world_id)
        if not player or not player.team_id or not player.owner_team_id:
            continue
        if str(player.team_id) == str(player.owner_team_id):
            continue

        seen_team_ids = {str(tx.team_id) for tx in txs}
        if str(player.owner_team_id) not in seen_team_ids:
            owner_team = await get_in_world(Team, player.owner_team_id, world_id)
            if owner_team:
                await Transaction(
                    world_id=world_id,
                    team_id=str(player.owner_team_id),
                    team_name=owner_team.name,
                    type="credit",
                    category="loan",
                    description=f"Emprestimo de {player.name}",
                    amount=0,
                    date=datetime.utcnow(),
                    reference_id=str(player.id),
                    reference_type="player",
                ).insert()

        if str(player.team_id) not in seen_team_ids:
            current_team = await get_in_world(Team, player.team_id, world_id)
            if current_team:
                await Transaction(
                    world_id=world_id,
                    team_id=str(player.team_id),
                    team_name=current_team.name,
                    type="debit",
                    category="loan",
                    description=f"Emprestimo de {player.name}",
                    amount=0,
                    date=datetime.utcnow(),
                    reference_id=str(player.id),
                    reference_type="player",
                ).insert()


TYPE_TO_CATEGORIES = {
    "": ["transfer", "loan", "free_agent"],
    "all": ["transfer", "loan", "free_agent"],
    "buy_sell": ["transfer"],
    "free_agent": ["free_agent"],
    "loan": ["loan"],
}


def _season_year(season: str) -> Optional[int]:
    season = (season or "").strip()
    if len(season) >= 4 and season[:4].isdigit():
        return int(season[:4])
    return None


@router.get("/history-filters")
async def transfer_history_filters(world_id: str = Query("legacy"), league_id: Optional[str] = None):
    leagues = await League.find(League.world_id == world_id).sort("country").to_list()
    result = {
        "leagues": [
            {"id": str(l.id), "name": l.name, "country": l.country, "season": l.season}
            for l in leagues
        ],
        "seasons": sorted({l.season for l in leagues}, reverse=True),
        "teams": [],
    }
    league = next((l for l in leagues if str(l.id) == league_id), None) if league_id else None
    if league:
        team_oids = [ObjectId(t) for t in league.teams if ObjectId.is_valid(t)]
        teams = await Team.find({"_id": {"$in": team_oids}, "world_id": world_id}).sort("name").to_list()
        result["teams"] = [{"id": str(t.id), "name": t.name, "logo_url": t.logo_url} for t in teams]
    return result


@router.get("/history")
async def transfer_history(
    team_id: Optional[str] = None,
    league_id: Optional[str] = None,
    season: Optional[str] = None,
    type: Optional[str] = None,
    limit: int = 80,
    world_id: str = Query("legacy"),
):
    await _repair_missing_loan_history(world_id)
    categories = TYPE_TO_CATEGORIES.get(type or "", TYPE_TO_CATEGORIES[""])
    query: dict = {"world_id": world_id, "category": {"$in": categories}}

    year = _season_year(season) if season else None
    if year:
        # A pre-temporada (ate preseason_days antes de 1/abr) ja pertence a
        # temporada do ano seguinte (current_season) no resto do jogo - sem
        # isso, transacoes de marco (pre-temporada) sumiam do filtro por
        # temporada, indo parar no ano anterior.
        state = await GameState.find_one(GameState.world_id == world_id)
        preseason_days = max(0, int(getattr(state, "preseason_days", 10) or 10) - 1) if state else 9
        anchor = state.season_anchor(year) if state else datetime(year, 4, 1)
        anchor_next = state.season_anchor(year + 1) if state else datetime(year + 1, 4, 1)
        query["date"] = {
            "$gte": anchor - timedelta(days=preseason_days),
            "$lt": anchor_next - timedelta(days=preseason_days),
        }

    league_team_ids = None
    if league_id:
        league = await League.get(league_id)
        league_team_ids = set(league.teams) if league else set()

    max_limit = max(1, min(limit, 200))
    return await _serialize_transfer_transactions(query, max_limit, league_team_ids=league_team_ids, team_id_filter=team_id or None)


def _contract_ends_this_season(player: Player) -> bool:
    return bool(player.contract_end and player.contract_end.year <= datetime.utcnow().year)


async def _is_essential_team_player(player: Player) -> bool:
    if not player.team_id:
        return False
    teammates = await Player.find(Player.team_id == player.team_id, Player.world_id == player.world_id).to_list()
    position = str(player.position.value if hasattr(player.position, "value") else player.position)
    group_by_position = {
        "CB": "defense", "LB": "defense", "RB": "defense",
        "CDM": "midfield", "CM": "midfield", "CAM": "midfield",
        "LW": "attack", "RW": "attack", "ST": "attack",
    }
    group = group_by_position.get(position, "goalkeeper")
    expected_depth = {
        "goalkeeper": 2,
        "defense": 7,
        "midfield": 6,
        "attack": 5,
    }.get(group, 4)
    same_position = [
        p for p in teammates
        if str(p.position.value if hasattr(p.position, "value") else p.position) == position
    ]
    pool = same_position or teammates
    if not pool:
        return False
    average = sum(int(p.overall or 0) for p in pool) / len(pool)
    sorted_team = sorted(teammates, key=lambda p: int(p.overall or 0), reverse=True)
    top_ids = {str(p.id) for p in sorted_team[:11]}
    if str(player.id) in top_ids or int(player.overall or 0) >= average:
        return True

    same_group = [
        p for p in teammates
        if group_by_position.get(str(p.position.value if hasattr(p.position, "value") else p.position), "goalkeeper") == group
    ]
    same_group.sort(key=lambda p: float(p.overall or 0), reverse=True)
    group_ids = [str(p.id) for p in same_group]
    if str(player.id) in set(group_ids[: max(2, expected_depth // 2)]):
        return True

    player_overall = float(player.overall or 0)
    good_cover = [
        p for p in same_group
        if str(p.id) != str(player.id) and float(p.overall or 0) >= player_overall - 2
    ]
    if len(good_cover) < expected_depth:
        return True

    position_cover = [
        p for p in same_position
        if str(p.id) != str(player.id) and float(p.overall or 0) >= player_overall - 3
    ]
    return len(position_cover) < 2


async def _add_player_to_team(player: Player, team: Team):
    player_id = str(player.id)
    if player_id not in team.starter_ids and player_id not in team.bench_ids:
        team.bench_ids.append(player_id)
    await team.replace()


async def _remove_player_from_team(player_id: str, team_id: Optional[str]):
    if not team_id:
        return
    team = await Team.get(team_id)
    if not team:
        return
    team.starter_ids = [pid for pid in team.starter_ids if pid != player_id]
    team.bench_ids = [pid for pid in team.bench_ids if pid != player_id]
    await team.replace()


async def _candidate_teams(user_team_id: str, league_id: Optional[str]):
    league = await League.get(league_id) if league_id else None
    if not league:
        leagues = await League.find({"teams": user_team_id}).to_list()
        league = leagues[0] if leagues else None
    team_ids = list(league.teams) if league else []
    if user_team_id not in team_ids:
        team_ids.insert(0, user_team_id)
    team_ids = team_ids[:4]
    teams = []
    for team_id in team_ids:
        team = await Team.get(team_id)
        if team:
            teams.append(team)
    return teams


async def _best_ai_free_agent_offer(player: Player, user_team_id: str, league_id: Optional[str]):
    teams = [t for t in await _candidate_teams(user_team_id, league_id) if str(t.id) != user_team_id]
    if not teams:
        return {"team_id": None, "team": "outro clube", "salary": 0, "years": 1, "score": 0}

    base_salary = max(int(player.salary or 0), int((player.market_value or 0) / 1800), 15000)
    offers = []
    for idx, team in enumerate(teams):
        prestige = max(int(getattr(team, "prestige", 50) or 50), 1)
        salary = round(base_salary * (0.75 + prestige / 160 + idx * 0.04))
        years = 1 + ((prestige + idx) % 3)
        score = salary * years * _salary_periods_per_year(team)
        offers.append({
            "team_id": str(team.id),
            "team": team.name,
            "salary": salary,
            "years": years,
            "score": score,
        })
    offers.sort(key=lambda row: (row["score"], row["salary"]), reverse=True)
    return offers[0]


async def _sign_free_agent(player: Player, team: Team, salary: int, years: int, description: Optional[str] = None):
    signing_bonus = round(int(player.market_value or 0) * 0.5)
    signing_bonus_months = max(1, years * 12)
    player.team_id = str(team.id)
    player.owner_team_id = None
    player.status = PlayerStatus.CONTRATADO
    player.salary = int(salary)
    player.signing_bonus_total = signing_bonus
    player.signing_bonus_monthly = round(signing_bonus / signing_bonus_months)
    player.signing_bonus_months = signing_bonus_months
    player.contract_end = datetime(datetime.utcnow().year + years, 12, 31)
    await player.replace()
    await _add_player_to_team(player, team)
    await Transaction(
        team_id=str(team.id),
        team_name=team.name,
        type="debit",
        category="free_agent",
        description=description or f"Contrato com agente livre: {player.name}",
        amount=-signing_bonus,
        date=datetime.utcnow(),
        reference_id=str(player.id),
        reference_type="player",
    ).insert()


@router.post("/propose")
async def propose_transfer(req: ProposalRequest):
    world_id = req.world_id
    player = await get_in_world(Player, req.player_id, world_id)
    if not player:
        raise HTTPException(404, "Jogador nao encontrado")
    if player.is_retired:
        raise HTTPException(400, "Jogador aposentado nao esta disponivel no mercado")

    user_team = await get_in_world(Team, req.user_team_id, world_id)
    if not user_team:
        raise HTTPException(404, "Time do usuario nao encontrado")

    proposal_type = req.proposal_type.lower()
    if proposal_type not in {"buy", "loan", "free_agent"}:
        raise HTTPException(400, "Tipo de proposta invalido")

    player_team_id = _normalize_optional(player.team_id)
    player_status = player.status.value if hasattr(player.status, "value") else player.status

    if player_team_id == str(user_team.id):
        raise HTTPException(400, "O jogador ja pertence ao seu clube")

    if proposal_type == "buy" and (player_status == PlayerStatus.LIVRE.value or not player_team_id):
        raise HTTPException(400, "Use free_agent para jogadores livres")
    if proposal_type == "loan" and (player_status == PlayerStatus.LIVRE.value or not player_team_id):
        raise HTTPException(400, "Jogadores livres nao podem ser emprestados")
    if proposal_type == "free_agent" and player_status != PlayerStatus.LIVRE.value and player_team_id:
        raise HTTPException(400, "Este jogador nao esta livre")

    state = await GameState.find_one(GameState.world_id == world_id)
    if not state:
        state = GameState(world_id=world_id)
        await state.insert()
    proposal = TransferProposal(
        world_id=world_id,
        player_id=str(player.id),
        from_team_id=player_team_id if proposal_type != "free_agent" else None,
        to_team_id=str(user_team.id),
        offer_type=proposal_type,
        status="pending",
        offer_details={
            "offered_value": int(req.offered_value or 0),
            "offered_salary": int(req.offered_salary or 0),
            "offered_signing_bonus": int(req.offered_signing_bonus or 0),
            "contract_duration_years": int(req.contract_duration_years or 0),
            "season": int(state.current_season),
            "league_id": req.league_id,
            "user_initiated": True,
        },
        created_at_day=state.current_day,
        resolves_at_day=state.current_day + 2,
    )
    await proposal.insert()

    return {
        "status": "PENDING",
        "message": "Proposta enviada e esta em analise.",
        "proposal_id": str(proposal.id),
        "player_id": str(player.id),
        "from_team_id": proposal.from_team_id,
        "to_team_id": proposal.to_team_id,
        "offer_type": proposal.offer_type,
        "created_at_day": proposal.created_at_day,
        "resolves_at_day": proposal.resolves_at_day,
    }

    if proposal_type == "buy":
        if player_status == PlayerStatus.LIVRE.value or not player_team_id:
            raise HTTPException(400, "Use free_agent para jogadores livres")
        seller = await Team.get(player_team_id)
        if not seller:
            raise HTTPException(404, "Clube vendedor nao encontrado")

        market_value = int(player.market_value or 0)
        min_acceptable = round(market_value * 0.3) if _contract_ends_this_season(player) else market_value
        offered = int(req.offered_value or 0)
        if offered < min_acceptable:
            return {
                "status": "REFUSED",
                "message": "Proposta recusada. O clube exige pelo menos " + str(min_acceptable) + ".",
                "min_acceptable": min_acceptable,
            }

        seller.finances.balance += offered
        user_team.finances.balance -= offered
        user_team.finances.transfer_budget = max(0, user_team.finances.transfer_budget - offered)
        seller.starter_ids = [pid for pid in seller.starter_ids if pid != str(player.id)]
        seller.bench_ids = [pid for pid in seller.bench_ids if pid != str(player.id)]
        await _add_player_to_team(player, user_team)
        player.team_id = str(user_team.id)
        player.owner_team_id = None
        player.status = PlayerStatus.CONTRATADO
        await player.replace()
        await seller.replace()
        await user_team.replace()

        tx_date = datetime.utcnow()
        await Transaction(
            team_id=str(user_team.id),
            team_name=user_team.name,
            type="debit",
            category="transfer",
            description=f"Compra de {player.name}",
            amount=-offered,
            date=tx_date,
            reference_id=str(player.id),
            reference_type="player",
        ).insert()
        await Transaction(
            team_id=str(seller.id),
            team_name=seller.name,
            type="credit",
            category="transfer",
            description=f"Venda de {player.name}",
            amount=offered,
            date=tx_date,
            reference_id=str(player.id),
            reference_type="player",
        ).insert()

        return {
            "status": "ACCEPTED",
            "message": "O clube aceitou a proposta. Jogador adicionado ao elenco.",
            "min_acceptable": min_acceptable,
            "player_team_id": str(user_team.id),
        }

    if proposal_type == "loan":
        if player_status == PlayerStatus.LIVRE.value or not player_team_id:
            raise HTTPException(400, "Jogadores livres nao podem ser emprestados")
        if await _is_essential_team_player(player):
            return {
                "status": "REFUSED",
                "message": "O clube nao aceita emprestar um jogador titular ou essencial.",
            }

        loan_end = datetime(datetime.utcnow().year, 12, 31)
        await _remove_player_from_team(str(player.id), player_team_id)
        await _add_player_to_team(player, user_team)
        player.owner_team_id = player_team_id
        player.team_id = str(user_team.id)
        player.status = PlayerStatus.EMPRESTADO
        player.loan_end = loan_end
        await player.replace()
        await Transaction(
            team_id=str(user_team.id),
            team_name=user_team.name,
            type="debit",
            category="loan",
            description=f"Emprestimo de {player.name}",
            amount=0,
            date=datetime.utcnow(),
            reference_id=str(player.id),
            reference_type="player",
        ).insert()
        return {
            "status": "ACCEPTED",
            "message": "Proposta aceita. O jogador chega por emprestimo ate o fim da temporada.",
            "loan_end": loan_end.isoformat(),
            "player_team_id": str(user_team.id),
        }

    if proposal_type == "free_agent":
        if player_status != PlayerStatus.LIVRE.value and player_team_id:
            raise HTTPException(400, "Este jogador nao esta livre")
        salary = int(req.offered_salary or 0)
        years = max(1, min(5, int(req.contract_duration_years or 1)))
        user_score = salary * years * _salary_periods_per_year(user_team)
        best_ai = await _best_ai_free_agent_offer(player, str(user_team.id), req.league_id)

        if user_score > best_ai["score"] or (user_score == best_ai["score"] and salary >= best_ai["salary"]):
            await _sign_free_agent(player, user_team, salary, years)
            return {
                "status": "ACCEPTED",
                "message": f"O jogador escolheu o seu time. Proposta do {best_ai['team']} recusada por ele.",
                "user_score": user_score,
                "best_ai_proposal": best_ai,
                "player_team_id": str(user_team.id),
            }

        winner = await Team.get(best_ai["team_id"]) if best_ai.get("team_id") else None
        if winner:
            await _sign_free_agent(
                player,
                winner,
                best_ai["salary"],
                best_ai["years"],
                f"Contrato com agente livre: {player.name} venceu leilao contra usuario",
            )
        return {
            "status": "REFUSED",
            "message": f"O jogador recusou sua proposta e assinou com o {best_ai['team']}.",
            "user_score": user_score,
            "best_ai_proposal": best_ai,
            "player_team_id": best_ai.get("team_id"),
        }

    raise HTTPException(400, "Tipo de proposta invalido")
