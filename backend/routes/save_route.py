from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from models.game_save import GameSave
from models.coach import Coach
from models.league import League
from models.match import Match
from models.team import Team
from models.user_team import UserTeam
from models.notification import Notification
from models.sponsorship import Sponsorship
from services.world_scope import get_in_world
from services.manager_service import appoint_user_manager, goal_label, season_goal

router = APIRouter()


async def _notify_season_sponsorship_summary(world_id: str, team_id: str, team_name: str, season) -> None:
    """Informational notification, once per save start, showing the club's main
    and general sponsorship values for the current season (kit supplier left out)."""
    already_sent = await Notification.find_one(
        Notification.world_id == world_id,
        Notification.team_id == team_id,
        Notification.type == "season_sponsorship_summary",
    )
    if already_sent:
        return
    sponsorships = await Sponsorship.find(
        Sponsorship.team_id == team_id,
        Sponsorship.world_id == world_id,
        Sponsorship.status == "active",
    ).to_list()
    by_category = {s.category: s for s in sponsorships}
    main = by_category.get("main")
    general = by_category.get("general")
    if not main and not general:
        return

    def _line(label: str, sponsorship) -> str:
        if not sponsorship:
            return f"{label}: sem patrocinador definido."
        value = f"R$ {sponsorship.value_per_year:,.0f}/ano".replace(",", ".")
        return f"{label}: {sponsorship.sponsor_name} - {value}"

    content = f"{_line('Patrocinador Principal', main)}\n{_line('Outros Patrocinios / Acordos Gerais', general)}"
    await Notification(
        world_id=world_id, team_id=team_id,
        title=f"Patrocinios da temporada {season}",
        content=content,
        type="season_sponsorship_summary",
        status="INFO",
        created_at_round=0,
        expires_at_round=1_000_000,
        payload={
            "season": str(season),
            "main_sponsor": main.sponsor_name if main else None,
            "main_value_per_year": main.value_per_year if main else 0,
            "general_sponsor": general.sponsor_name if general else None,
            "general_value_per_year": general.value_per_year if general else 0,
        },
    ).insert()


class SaveCreateRequest(BaseModel):
    league_id: Optional[str] = None
    user_team_id: Optional[str] = None
    save_name: Optional[str] = None


class SelectSaveTeamRequest(BaseModel):
    league_id: str
    team_id: str


class SaveUpdateRequest(BaseModel):
    league_id: Optional[str] = None
    current_round: Optional[int] = None
    balance: Optional[int] = None
    results: Optional[list[dict]] = None


def serialize_save(save: GameSave) -> dict:
    return {
        "save_id": str(save.id),
        "save_name": save.save_name,
        "created_at": save.created_at,
        "updated_at": save.updated_at,
        "league_id": save.league_id,
        "season": save.season,
        "current_round": save.current_round,
        "user_team_id": save.user_team_id,
        "user_team_name": save.user_team_name,
        "balance": save.balance,
        "finance_currency": save.finance_currency,
        "display_currency": save.display_currency,
        "results": save.results,
        "manager": {
            "name": "Você",
            "reputation": save.manager_reputation,
            "employed": save.manager_employed,
            "team_id": save.manager_team_id,
            "goal": save.manager_goal,
            "goal_label": goal_label(save.manager_goal),
            "board_confidence": save.manager_board_confidence,
            "fan_confidence": save.manager_fan_confidence,
            "offers": save.manager_offers or [],
            "history": (save.manager_history or [])[-10:],
        },
    }


def get_current_round(league: League) -> int:
    for round_item in league.rounds:
        if round_item.status != "played":
            return round_item.round_number
    return league.rounds[-1].round_number if league.rounds else 1


async def refresh_save_from_league(save: GameSave) -> GameSave:
    league = await get_in_world(League, save.league_id, save.world_id) if save.league_id else None
    team = await get_in_world(Team, save.user_team_id, save.world_id) if save.user_team_id else None
    if league:
        save.season = league.season
        save.current_round = get_current_round(league)
        save.results = await collect_results(league)
    if team:
        save.balance = int(getattr(team.finances, "balance", 0) or 0)
        save.manager_goal = season_goal(team.division, team.prestige)
        save.manager_board_confidence = team.board_confidence
        save.manager_fan_confidence = team.fan_confidence
    save.updated_at = datetime.utcnow()
    await save.replace()
    return save


async def collect_results(league: League) -> list[dict]:
    results = []
    for round_item in league.rounds:
        for league_match in round_item.matches:
            if not league_match.played or not league_match.match_id:
                continue
            match = await get_in_world(Match, league_match.match_id, league.world_id)
            if not match:
                continue
            home = await get_in_world(Team, league_match.home_team_id, league.world_id)
            away = await get_in_world(Team, league_match.away_team_id, league.world_id)
            results.append({
                "round": round_item.round_number,
                "home": home.name if home else league_match.home_team_id,
                "away": away.name if away else league_match.away_team_id,
                "home_team_id": league_match.home_team_id,
                "away_team_id": league_match.away_team_id,
                "match_id": league_match.match_id,
                "score": match.score.dict() if hasattr(match.score, "dict") else match.score,
            })
    return results


async def build_save_snapshot(req: SaveCreateRequest) -> GameSave:
    user_team = await UserTeam.find_one(UserTeam.world_id == "legacy")
    user_team_id = req.user_team_id or (user_team.team_id if user_team else None)
    if not user_team_id:
        raise HTTPException(400, "Nenhum time do usuario selecionado")

    team = await get_in_world(Team, user_team_id, "legacy")
    if not team:
        raise HTTPException(404, "Time do usuario nao encontrado")

    league = await get_in_world(League, req.league_id, "legacy") if req.league_id else None
    if not league:
        leagues = await League.find({"teams": user_team_id, "world_id": "legacy"}).to_list()
        league = leagues[0] if leagues else None
    if not league:
        raise HTTPException(404, "Liga ativa nao encontrada")

    return GameSave(
        save_name=req.save_name or f"Meu Save - {team.name}",
        league_id=str(league.id),
        season=league.season,
        current_round=get_current_round(league),
        user_team_id=str(team.id),
        user_team_name=team.name,
        balance=int(getattr(team.finances, "balance", 0) or 0),
        results=await collect_results(league),
    )


@router.post("/create")
async def create_save(req: SaveCreateRequest = SaveCreateRequest()):
    save = await build_save_snapshot(req)
    await save.insert()
    return {"save_id": str(save.id), **serialize_save(save)}


@router.get("/list")
async def list_saves():
    saves = await GameSave.find_all().sort("-updated_at").to_list()
    return [
        {
            "save_id": str(save.id),
            "world_id": save.world_id,
            "save_name": save.save_name,
            "user_team_name": save.user_team_name,
            "season": save.season,
            "current_round": save.current_round,
            "updated_at": save.updated_at,
        }
        for save in saves
    ]


@router.get("/{save_id}")
async def get_save(save_id: str):
    save = await GameSave.get(save_id)
    if not save:
        raise HTTPException(404, "Save nao encontrado")
    save = await refresh_save_from_league(save)
    return serialize_save(save)


@router.post("/{save_id}/load")
async def load_save(save_id: str):
    save = await GameSave.get(save_id)
    if not save:
        raise HTTPException(404, "Save nao encontrado")
    save = await refresh_save_from_league(save)

    user_team = await UserTeam.find_one(UserTeam.world_id == save.world_id)
    if user_team:
        user_team.team_id = save.user_team_id
        await user_team.replace()
    else:
        user_team = UserTeam(world_id=save.world_id, team_id=save.user_team_id)
        await user_team.insert()

    return {
        "league_id": save.league_id,
        "user_team_id": save.user_team_id,
        "current_round": save.current_round,
        "save_id": str(save.id),
    }


@router.post("/{save_id}/select-team")
async def select_save_team(save_id: str, req: SelectSaveTeamRequest):
    save = await GameSave.get(save_id)
    if not save:
        raise HTTPException(404, "Save nao encontrado")
    league = await get_in_world(League, req.league_id, save.world_id)
    team = await get_in_world(Team, req.team_id, save.world_id)
    if not league or not team or req.team_id not in league.teams:
        raise HTTPException(404, "Time ou liga nao pertence a este save")

    user_team = await UserTeam.find_one(UserTeam.world_id == save.world_id)
    save.league_id = str(league.id)
    save.season = league.season
    save.current_round = get_current_round(league)
    save.user_team_id = str(team.id)
    save.user_team_name = team.name
    save.save_name = f"Meu Save - {team.name}"
    save.balance = int(getattr(team.finances, "balance", 0) or 0)
    # Moeda de exibicao default pelo pais do clube escolhido; o jogador pode
    # trocar depois (America do Sul = R$, Europa = €).
    save.display_currency = "BRL" if (team.country or "Brasil") == "Brasil" else "EUR"
    manager = await appoint_user_manager(save, team, save.current_round, "appointed" if not save.manager_history else "accepted_job")
    if not manager:
        raise HTTPException(409, "A mudança não atende às regras de atratividade ou ao limite de trocas do treinador.")
    is_first_pick = user_team is None
    if user_team:
        user_team.team_id = req.team_id
        user_team.updated_at = datetime.utcnow()
        await user_team.replace()
    else:
        await UserTeam(world_id=save.world_id, team_id=req.team_id).insert()
    save.updated_at = datetime.utcnow()
    await save.replace()
    await _notify_season_sponsorship_summary(save.world_id, str(team.id), team.name, save.season)
    if is_first_pick:
        from services.transfer_service import TransferService
        from services.europe_lab_service import EUROPE_COUNTRIES
        from models.game_state import GameState
        if (team.country or "") in EUROPE_COUNTRIES:
            # Save novo de clube europeu: temporada comeca 1/ago (nao 1/abr) -
            # so aqui, na primeira escolha de clube; saves ja existentes (sem
            # essa troca) mantem o default 1/abr intocado.
            state = await GameState.find_one(GameState.world_id == save.world_id)
            if state and state.current_day <= 1:
                state.season_start_month = 8
                state.season_start_day = 1
                await state.replace()
        await TransferService.seed_initial_loan_list(save.world_id, req.team_id)
    return serialize_save(save)


class AcceptManagerOfferRequest(BaseModel):
    team_id: str


@router.post("/{save_id}/manager/accept")
async def accept_manager_offer(save_id: str, req: AcceptManagerOfferRequest):
    save = await GameSave.get(save_id)
    if not save:
        raise HTTPException(404, "Save nao encontrado")
    offer = next((item for item in (save.manager_offers or []) if item.get("team_id") == req.team_id), None)
    if not offer:
        raise HTTPException(404, "Proposta de clube nao encontrada")
    team = await get_in_world(Team, req.team_id, save.world_id)
    if not team:
        raise HTTPException(404, "Clube nao pertence a este save")
    leagues = await League.find(
        League.world_id == save.world_id,
        League.teams == req.team_id,
        League.season == save.season,
    ).to_list()
    if not leagues:
        leagues = await League.find(League.world_id == save.world_id, League.teams == req.team_id).sort("-season").to_list()
    if not leagues:
        raise HTTPException(409, "O clube ainda nao tem liga nesta carreira")
    league = leagues[0]
    save.league_id = str(league.id)
    save.user_team_id = str(team.id)
    save.user_team_name = team.name
    save.current_round = get_current_round(league)
    manager = await appoint_user_manager(save, team, save.current_round, "accepted_job")
    if not manager:
        raise HTTPException(409, "A proposta não atende às regras de atratividade ou ao limite de trocas do treinador.")
    user_team = await UserTeam.find_one(UserTeam.world_id == save.world_id)
    if user_team:
        user_team.team_id = str(team.id)
        await user_team.replace()
    else:
        await UserTeam(world_id=save.world_id, team_id=str(team.id)).insert()
    await save.replace()
    await _notify_season_sponsorship_summary(save.world_id, str(team.id), team.name, save.season)
    return serialize_save(save)


class SetDisplayCurrencyRequest(BaseModel):
    display_currency: str


@router.post("/{save_id}/display-currency")
async def set_display_currency(save_id: str, req: SetDisplayCurrencyRequest):
    save = await GameSave.get(save_id)
    if not save:
        raise HTTPException(404, "Save nao encontrado")
    if req.display_currency not in ("BRL", "EUR"):
        raise HTTPException(400, "Moeda invalida: use BRL ou EUR")
    save.display_currency = req.display_currency
    await save.replace()
    return serialize_save(save)


@router.delete("/{save_id}")
async def delete_save(save_id: str):
    save = await GameSave.get(save_id)
    if not save:
        raise HTTPException(404, "Save nao encontrado")
    await save.delete()
    return {"ok": True}


@router.post("/{save_id}/update")
async def update_save(save_id: str, req: SaveUpdateRequest = SaveUpdateRequest()):
    save = await GameSave.get(save_id)
    if not save:
        raise HTTPException(404, "Save nao encontrado")

    league_id = req.league_id or save.league_id
    league = await get_in_world(League, league_id, save.world_id) if league_id else None
    team = await get_in_world(Team, save.user_team_id, save.world_id) if save.user_team_id else None

    if league:
        save.league_id = str(league.id)
        save.season = league.season
        save.current_round = req.current_round or get_current_round(league)
        save.results = req.results if req.results is not None else await collect_results(league)
    elif req.current_round is not None:
        save.current_round = req.current_round

    if req.balance is not None:
        save.balance = req.balance
    elif team:
        save.balance = int(getattr(team.finances, "balance", 0) or 0)

    save.updated_at = datetime.utcnow()
    await save.replace()
    return serialize_save(save)
