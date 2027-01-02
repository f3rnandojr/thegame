from __future__ import annotations

import os
import random
from datetime import datetime
from typing import Optional

# Noticia de contratacao/demissao de tecnico de outro clube (CPU) na caixa de
# entrada: ligada por padrao. Quando o evento e do proprio clube do save
# (contratacao/demissao do tecnico dele mesmo), a noticia sempre chega,
# independente disso.
NOTIFY_CPU_COACHES = os.getenv("NOTIFY_CPU_COACHES", "true").lower() == "true"

from models.coach import Coach, CoachTitle
from models.coach_history import CoachHistory
from models.game_save import GameSave
from models.notification import Notification
from models.standings import Standings
from models.team import Team
from services.world_scope import get_in_world
from services.coach_rules import (
    COACH_SACK_MAX_WIN_RATE,
    COACH_SACK_MIN_GAMES,
    FAN_DISMISSAL_CHANCE,
    FAN_DISMISSAL_THRESHOLD,
    GOAL_BIG_PRESTIGE_MIN,
    GOAL_MEDIUM_PRESTIGE_MIN,
    GOAL_TARGET_POSITION_10,
    LOSS_STREAK_ALERT_THRESHOLD,
    MAX_COACH_MOVES_PER_SEASON,
    MIN_REPUTATION_MARGIN,
    RELEGATION_DISMISSAL_BONUS,
    SERIE_B_ATTRACTIVENESS_PENALTY,
    coach_accepts_offer,
)


def _int_value(value, default: int) -> int:
    return default if value is None else int(value)


def season_goal(division: int | None, prestige: int | None) -> str:
    division = int(division or 1)
    prestige = max(0, min(100, _int_value(prestige, 50)))
    if prestige >= GOAL_BIG_PRESTIGE_MIN:
        return "title" if division == 1 else "promotion"
    if prestige >= GOAL_MEDIUM_PRESTIGE_MIN:
        return "mid_table"
    return "avoid_relegation"


def goal_target_position(goal: str, size: int) -> int:
    """Posicao maxima aceitavel para a meta, dado o tamanho da liga.
    Calibrado em GOAL_TARGET_POSITION_10 para ligas de 10 times; outros
    tamanhos usam uma proporcao equivalente como fallback."""
    size = max(1, int(size or 1))
    if size == 10 and goal in GOAL_TARGET_POSITION_10:
        return GOAL_TARGET_POSITION_10[goal]
    if goal == "title":
        return max(1, round(size * 0.4))
    if goal == "mid_table":
        return max(1, round(size * 0.7))
    return max(1, size - 2)


def goal_label(goal: str | None) -> str:
    return {
        "title": "Disputar o título",
        "promotion": "Conquistar o acesso",
        "mid_table": "Terminar no meio da tabela",
        "avoid_relegation": "Evitar o rebaixamento",
    }.get(goal or "avoid_relegation", "Evitar o rebaixamento")


async def append_coach_history(
    team: Team,
    previous: Coach | None,
    new: Coach | None,
    reason: str,
    round_number: int | None = None,
    season: str | None = None,
) -> None:
    await CoachHistory(
        world_id=team.world_id,
        team_id=str(team.id),
        team_name=team.name,
        previous_coach_id=str(previous.id) if previous else None,
        previous_coach_name=previous.name if previous else None,
        new_coach_id=str(new.id) if new else None,
        new_coach_name=new.name if new else None,
        reason=reason,
        round_number=round_number,
        season=season,
    ).insert()


async def adjust_manager_reputation(world_id: str, team_id: str, delta: int, reason: str, season: str, competition: str | None = None) -> None:
    team = await get_in_world(Team, team_id, world_id)
    if not team or not team.coach_id:
        return
    already_applied = await CoachHistory.find_one(
        CoachHistory.world_id == world_id,
        CoachHistory.team_id == team_id,
        CoachHistory.season == season,
        CoachHistory.reason == reason,
    )
    if already_applied:
        return
    coach = await get_in_world(Coach, team.coach_id, world_id)
    if coach:
        coach.reputation = max(0, min(100, _int_value(coach.reputation, 50) + delta))
        if reason == "league_title":
            coach.titles_won += 1
            coach.titles.append(CoachTitle(
                competition=competition or "Título",
                season=season,
                team_id=team_id,
                team_name=team.name,
            ))
        await coach.replace()
    if coach and coach.is_user_manager:
        save = await GameSave.find_one(GameSave.world_id == world_id, GameSave.manager_team_id == team_id, GameSave.manager_employed == True)
        if save:
            save.manager_reputation = max(0, min(100, _int_value(save.manager_reputation, 50) + delta))
            save.manager_history = [*(save.manager_history or []), {
                "team_id": team_id, "team_name": team.name, "event": reason,
                "season": season, "round": 0, "reputation": save.manager_reputation,
            }]
            await save.replace()
    await append_coach_history(team, coach, coach, reason, 0, season)


def club_attractiveness(team: Team) -> int:
    prestige = max(0, min(100, _int_value(team.prestige, 50)))
    return max(0, prestige - (SERIE_B_ATTRACTIVENESS_PENALTY if team.division == 2 else 0))


def _find_coach_plan(
    vacancy: Team,
    assigned: dict[str, Team],
    coaches: list[Coach],
    protected_user_ids: set[str],
    excluded: set[str],
    moves: dict[str, int],
    used: set[str] | None = None,
):
    used = used or set()
    vacancy_prestige = _int_value(vacancy.prestige, 50)
    candidates = []
    for coach in coaches:
        coach_id = str(coach.id)
        if coach_id in used or coach_id in excluded or coach_id in protected_user_ids or coach.is_user_manager:
            continue
        accepts = coach_accepts_offer(vacancy_prestige, coach.reputation, getattr(coach, "unemployed_seasons", 0))
        if not accepts or moves.get(coach_id, 0) >= MAX_COACH_MOVES_PER_SEASON:
            continue
        source = assigned.get(coach_id)
        if source:
            if club_attractiveness(vacancy) <= club_attractiveness(source):
                continue
        elif not coach.available:
            continue
        candidates.append((coach, source))

    candidates.sort(key=lambda item: (item[1] is not None, -int(item[0].reputation or 0), str(item[0].id)))
    for coach, source in candidates:
        coach_id = str(coach.id)
        if source is None:
            return [(vacancy, coach, None)]
        remaining = dict(assigned)
        remaining.pop(coach_id, None)
        source_plan = _find_coach_plan(
            source, remaining, coaches, protected_user_ids, excluded, moves, (used or set()) | {coach_id}
        )
        if source_plan:
            return [(vacancy, coach, source)] + source_plan
    return None


async def _season_move_counts(world_id: str, season: str) -> dict[str, int]:
    histories = await CoachHistory.find(CoachHistory.world_id == world_id, CoachHistory.season == season).to_list()
    counts: dict[str, int] = {}
    user_moves = {
        item.previous_coach_id for item in histories
        if item.reason == "manager_moved" and item.previous_coach_id
    }
    for item in histories:
        previous = item.previous_coach_id
        new = item.new_coach_id
        if item.reason == "manager_moved" and previous and previous != new:
            counts[previous] = counts.get(previous, 0) + 1
        elif item.reason == "coach_moved" and previous and previous != new:
            counts[previous] = counts.get(previous, 0) + 1
        elif item.reason in {"coach_hired", "ai_hired_no_coach"} and new and previous != new:
            counts[new] = counts.get(new, 0) + 1
        elif item.reason in {"dismissal", "appointed"} and previous:
            counts[previous] = counts.get(previous, 0) + 1
        elif item.reason == "accepted_job":
            if previous and previous != new:
                counts[previous] = counts.get(previous, 0) + 1
            if new and new not in user_moves and previous != new:
                counts[new] = counts.get(new, 0) + 1
    return counts


async def coach_move_count(world_id: str, season: str, coach_id: str) -> int:
    return (await _season_move_counts(world_id, season)).get(str(coach_id), 0)


async def can_fill_coach_vacancy(team: Team, season: str, exclude_coach_ids: set[str] | None = None) -> bool:
    teams = await Team.find(Team.world_id == team.world_id).to_list()
    coaches = await Coach.find(Coach.world_id == team.world_id).to_list()
    saves = await GameSave.find(GameSave.world_id == team.world_id).to_list()
    protected_user_ids = {str(save.manager_coach_id) for save in saves if save.manager_coach_id}
    assigned = {str(club.coach_id): club for club in teams if club.coach_id}
    return bool(_find_coach_plan(
        team,
        assigned,
        coaches,
        protected_user_ids,
        {str(value) for value in (exclude_coach_ids or set())},
        await _season_move_counts(team.world_id, season),
    ))


async def hire_available_coach(team: Team, exclude_id: str | None = None) -> Coach | None:
    clubs = await Team.find(Team.world_id == team.world_id).to_list()
    assigned = {str(club.coach_id) for club in clubs if club.coach_id}
    user_saves = await GameSave.find(GameSave.world_id == team.world_id).to_list()
    user_coach_ids = {str(save.manager_coach_id) for save in user_saves if save.manager_coach_id}
    team_prestige = _int_value(team.prestige, 50)
    coaches = await Coach.find(Coach.world_id == team.world_id).to_list()
    eligible = [
        coach for coach in coaches
        if str(coach.id) != str(exclude_id or "")
        and str(coach.id) not in assigned
        and str(coach.id) not in user_coach_ids
        and not coach.is_user_manager
        and coach_accepts_offer(team_prestige, coach.reputation, getattr(coach, "unemployed_seasons", 0))
    ]
    if not eligible:
        return None
    return max(eligible, key=lambda item: (int(item.reputation or 0), str(item.id)))


async def hire_any_available_coach(team: Team, exclude_id: str | None = None) -> Coach | None:
    """Fallback hire with no acceptance-rule check, so every club ends with a coach."""
    clubs = await Team.find(Team.world_id == team.world_id).to_list()
    assigned = {str(club.coach_id) for club in clubs if club.coach_id}
    user_saves = await GameSave.find(GameSave.world_id == team.world_id).to_list()
    user_coach_ids = {str(save.manager_coach_id) for save in user_saves if save.manager_coach_id}
    coaches = await Coach.find(Coach.world_id == team.world_id).to_list()
    eligible = [
        coach for coach in coaches
        if str(coach.id) != str(exclude_id or "")
        and str(coach.id) not in assigned
        and str(coach.id) not in user_coach_ids
        and not coach.is_user_manager
    ]
    if not eligible:
        return None
    return max(eligible, key=lambda item: (int(item.reputation or 0), str(item.id)))


async def fill_coach_vacancies(
    world_id: str,
    season: str,
    exclude_coach_ids: set[str] | None = None,
) -> list[dict]:
    teams = await Team.find(Team.world_id == world_id).to_list()
    coaches = await Coach.find(Coach.world_id == world_id).to_list()
    saves = await GameSave.find(GameSave.world_id == world_id).to_list()
    protected_user_ids = {str(save.manager_coach_id) for save in saves if save.manager_coach_id}
    excluded = {str(value) for value in (exclude_coach_ids or set())}
    moves = await _season_move_counts(world_id, season)
    changes = []

    while True:
        assigned = {str(team.coach_id): team for team in teams if team.coach_id}
        vacancies = sorted(
            (team for team in teams if not team.coach_id),
            key=lambda team: (-_int_value(team.prestige, 0), team.name),
        )
        if not vacancies:
            break

        filled = False
        for vacancy in vacancies:
            plan = _find_coach_plan(vacancy, assigned, coaches, protected_user_ids, excluded, moves)
            if not plan:
                continue
            for destination, coach, source in plan:
                coach_id = str(coach.id)
                if source and str(source.coach_id or "") == coach_id:
                    source.coach_id = None
                    source.current_formation = "4-3-3"
                    source.coach_grace_games_left = 3
                    source.coach_tenure_games = 0
                    source.coach_tenure_wins = 0
                    source.ultimatum_games_left = None
                    await source.replace()
                    await append_coach_history(source, coach, None, "coach_moved", 0, season)
                destination.coach_id = coach_id
                formation = getattr(coach.preferred_formation, "value", coach.preferred_formation)
                destination.current_formation = str(formation)
                destination.coach_grace_games_left = 3
                destination.coach_tenure_games = 0
                destination.coach_tenure_wins = 0
                destination.ultimatum_games_left = None
                await destination.replace()
                coach.available = False
                coach.is_user_manager = False
                coach.unemployed_seasons = 0
                await coach.replace()
                reason = "coach_moved" if source else "coach_hired"
                await append_coach_history(destination, None, coach, reason, 0, season)
                moves[coach_id] = moves.get(coach_id, 0) + 1
                changes.append({"team_id": str(destination.id), "coach_id": coach_id, "reason": reason})
                await _broadcast_manager_news(
                    world_id, 0, "Contratação", f"{destination.name} anuncia {coach.name}.",
                    event_team_id=str(destination.id),
                )
            filled = True
            break
        if not filled:
            break

    # Nenhum treinador aceitou dentro da regra de reputacao: todo clube termina com treinador.
    assigned = {str(team.coach_id): team for team in teams if team.coach_id}
    for vacancy in [team for team in teams if not team.coach_id]:
        coach = await hire_any_available_coach(vacancy, None)
        if not coach:
            continue
        coach_id = str(coach.id)
        vacancy.coach_id = coach_id
        formation = getattr(coach.preferred_formation, "value", coach.preferred_formation)
        vacancy.current_formation = str(formation)
        vacancy.coach_grace_games_left = 3
        vacancy.coach_tenure_games = 0
        vacancy.coach_tenure_wins = 0
        vacancy.ultimatum_games_left = None
        await vacancy.replace()
        coach.available = False
        coach.is_user_manager = False
        coach.unemployed_seasons = 0
        await coach.replace()
        await append_coach_history(vacancy, None, coach, "coach_hired", 0, season)
        moves[coach_id] = moves.get(coach_id, 0) + 1
        changes.append({"team_id": str(vacancy.id), "coach_id": coach_id, "reason": "coach_hired"})
        await _broadcast_manager_news(world_id, 0, "Contratação", f"{vacancy.name} anuncia {coach.name}.", event_team_id=str(vacancy.id))
    return changes


async def appoint_user_manager(save: GameSave, team: Team, round_number: int, reason: str = "appointment") -> Coach | None:
    manager = await get_in_world(Coach, save.manager_coach_id, save.world_id) if save.manager_coach_id else None
    current = await get_in_world(Coach, team.coach_id, save.world_id) if team.coach_id else None

    if save.manager_employed and save.manager_team_id and save.manager_team_id != str(team.id):
        previous_team = await get_in_world(Team, save.manager_team_id, save.world_id)
        if previous_team and club_attractiveness(team) <= club_attractiveness(previous_team):
            return None
        if previous_team and not await can_fill_coach_vacancy(previous_team, save.season):
            return None
    if reason == "accepted_job" and manager and await coach_move_count(save.world_id, save.season, str(manager.id)) >= MAX_COACH_MOVES_PER_SEASON:
        return None
    if reason == "accepted_job" and _int_value(save.manager_reputation, 50) < max(
        0, _int_value(team.prestige, 50) - MIN_REPUTATION_MARGIN
    ):
        return None

    if save.manager_employed and save.manager_team_id and save.manager_team_id != str(team.id):
        previous_team = await get_in_world(Team, save.manager_team_id, save.world_id)
        if previous_team:
            previous_team.coach_id = None
            previous_team.coach_tenure_games = 0
            previous_team.coach_tenure_wins = 0
            await previous_team.replace()
            await append_coach_history(previous_team, manager, None, "manager_moved", round_number, save.season)
            await fill_coach_vacancies(save.world_id, save.season)

    if manager is None:
        manager = current or await hire_available_coach(team)
    if current and manager and str(current.id) != str(manager.id):
        current.available = True
        current.is_user_manager = False
        await current.replace()
    if not manager:
        return None

    manager.available = False
    manager.is_user_manager = True
    manager.reputation = max(0, min(100, _int_value(save.manager_reputation, 50)))
    await manager.replace()
    team.coach_id = str(manager.id)
    team.current_formation = str(getattr(manager.preferred_formation, "value", manager.preferred_formation))
    team.season_goal = season_goal(team.division, team.prestige)
    team.coach_grace_games_left = 3
    team.coach_tenure_games = 0
    team.coach_tenure_wins = 0
    team.ultimatum_games_left = None
    await team.replace()
    await _broadcast_manager_news(save.world_id, round_number, "Contratação", f"{team.name} anuncia {manager.name}.", event_team_id=str(team.id))

    save.manager_coach_id = str(manager.id)
    save.manager_team_id = str(team.id)
    save.manager_employed = True
    save.manager_goal = team.season_goal
    save.manager_board_confidence = team.board_confidence
    save.manager_fan_confidence = team.fan_confidence
    save.manager_offers = []
    save.manager_history = [*(save.manager_history or []), {
        "team_id": str(team.id), "team_name": team.name, "event": reason,
        "season": save.season, "round": round_number, "reputation": save.manager_reputation,
    }]
    await save.replace()
    await append_coach_history(team, current, manager, reason, round_number, save.season)
    return manager


async def notify_team(team: Team, title: str, content: str, kind: str, round_number: int, payload: dict | None = None) -> None:
    await Notification(
        world_id=team.world_id,
        team_id=str(team.id),
        title=title,
        content=content,
        type=kind,
        status="PENDING",
        created_at_round=round_number,
        expires_at_round=round_number + 100,
        payload=payload or {},
    ).insert()


async def _broadcast_manager_news(world_id: str, round_number: int, title: str, content: str, event_team_id: str | None = None) -> None:
    """Manda a noticia (demissao/contratacao de qualquer clube, CPU ou do
    usuario) para a caixa de entrada de todo save ativo neste mundo - mesma
    caixa das notificacoes de transferencia. Quando o evento e de outro clube
    (nao o do proprio save) e NOTIFY_CPU_COACHES esta desligado, pula esse
    save - a noticia do proprio clube do save nunca e pulada."""
    saves = await GameSave.find(GameSave.world_id == world_id, GameSave.manager_employed == True).to_list()
    for save in saves:
        if not save.manager_team_id:
            continue
        is_own_club_event = event_team_id is not None and str(save.manager_team_id) == str(event_team_id)
        if not is_own_club_event and not NOTIFY_CPU_COACHES:
            continue
        await Notification(
            world_id=world_id,
            team_id=save.manager_team_id,
            title=title,
            content=content,
            type="manager_news",
            status="PENDING",
            created_at_round=round_number,
            expires_at_round=round_number + 100,
            payload={},
        ).insert()


async def _make_manager_offers(save: GameSave, former_team_id: str, round_number: int) -> None:
    teams = await Team.find(Team.world_id == save.world_id).to_list()
    candidates = [team for team in teams if str(team.id) != former_team_id]
    compatible = [
        team for team in candidates
        if save.manager_reputation >= max(0, _int_value(team.prestige, 50) - MIN_REPUTATION_MARGIN)
    ]
    save.manager_offers = []
    for team in sorted(compatible, key=lambda item: (-club_attractiveness(item), item.name))[:5]:
        save.manager_offers.append({
            "team_id": str(team.id),
            "team_name": team.name,
            "league_id": None,
            "required_reputation": max(0, _int_value(team.prestige, 50) - MIN_REPUTATION_MARGIN),
            "attractiveness": club_attractiveness(team),
            "created_round": round_number,
        })


async def _fire_manager(team: Team, coach: Coach | None, round_number: int, season: str) -> None:
    old_team_coach = coach
    saves = await GameSave.find(
        GameSave.world_id == team.world_id,
        GameSave.manager_employed == True,
        GameSave.manager_team_id == str(team.id),
    ).to_list()
    user_save = saves[0] if saves else None
    if coach:
        coach.reputation = max(0, _int_value(coach.reputation, 50) - 10)
        coach.available = user_save is None
        coach.is_user_manager = False
        await coach.replace()

    if user_save:
        user_save.manager_reputation = max(0, _int_value(user_save.manager_reputation, 50) - 10)
        user_save.manager_employed = False
        user_save.manager_coach_id = str(coach.id) if coach else user_save.manager_coach_id
        user_save.manager_team_id = None
        user_save.manager_history = [*(user_save.manager_history or []), {
            "team_id": str(team.id), "team_name": team.name, "event": "dismissed",
            "season": season, "round": round_number, "reputation": user_save.manager_reputation,
        }]
        await _make_manager_offers(user_save, str(team.id), round_number)
        await user_save.replace()
        await notify_team(
            team, "Demissão", f"A diretoria encerrou seu trabalho no {team.name}. Você está sem clube e recebeu propostas.",
            "manager_fired", round_number, {"offers": user_save.manager_offers},
        )

    team.coach_id = None
    team.current_formation = "4-3-3"
    team.coach_grace_games_left = 3
    team.coach_tenure_games = 0
    team.coach_tenure_wins = 0
    team.ultimatum_games_left = None
    await team.replace()
    await append_coach_history(team, old_team_coach, None, "dismissal", round_number, season)
    await _broadcast_manager_news(
        team.world_id, round_number,
        "Demissão",
        f"{team.name} demite {old_team_coach.name}." if old_team_coach else f"{team.name} demite o treinador.",
        event_team_id=str(team.id),
    )


async def apply_end_season_coach_rules(
    world_id: str,
    country: str,
    season: str,
    promoted_team_ids: set[str] | None = None,
    relegated_team_ids: set[str] | None = None,
) -> dict:
    from models.league import League
    from services.league_service import league_is_complete, sort_standings

    leagues = await League.find(
        League.world_id == world_id, League.country == country, League.season == season
    ).to_list()
    complete = [league for league in leagues if league_is_complete(league)]
    team_ids = {str(team_id) for league in complete for team_id in league.teams}
    if not team_ids:
        return {"dismissed": [], "vacancies_filled": []}

    champions: set[str] = set()
    for league in complete:
        table = sort_standings(await Standings.find(
            Standings.world_id == world_id, Standings.league_id == str(league.id)
        ).to_list())
        if table:
            champions.add(str(table[0].team_id))
    protected = champions | {str(value) for value in (promoted_team_ids or set())}
    relegated = {str(value) for value in (relegated_team_ids or set())}
    dismissed = []

    for team_id in sorted(team_ids):
        team = await get_in_world(Team, team_id, world_id)
        if not team:
            continue
        marker = await CoachHistory.find_one(
            CoachHistory.world_id == world_id,
            CoachHistory.team_id == team_id,
            CoachHistory.season == season,
            CoachHistory.reason == "season_coach_review",
        )
        if marker:
            continue

        coach = await get_in_world(Coach, team.coach_id, world_id) if team.coach_id else None
        chance = 0.0
        if team_id not in protected and team.fan_confidence < FAN_DISMISSAL_THRESHOLD:
            chance = FAN_DISMISSAL_CHANCE + (RELEGATION_DISMISSAL_BONUS if team_id in relegated else 0.0)
        if coach and chance > 0 and random.random() < min(1.0, chance):
            if (
                await coach_move_count(world_id, season, str(coach.id)) < MAX_COACH_MOVES_PER_SEASON
                and await can_fill_coach_vacancy(team, season, {str(coach.id)})
            ):
                await _fire_manager(team, coach, 0, season)
                dismissed.append({"team_id": team_id, "team_name": team.name, "coach_name": coach.name, "chance": chance})
                await fill_coach_vacancies(world_id, season, {str(coach.id)})

        team = await get_in_world(Team, team_id, world_id)
        if not team:
            continue
        team.consecutive_losses = 0
        team.loss_streak_alerted = False
        await team.replace()
        current = await get_in_world(Coach, team.coach_id, world_id) if team.coach_id else None
        await append_coach_history(team, current, current, "season_coach_review", 0, season)

    vacancies_filled = await fill_coach_vacancies(world_id, season)
    return {"dismissed": dismissed, "vacancies_filled": vacancies_filled}


async def review_match(world_id: str, team_id: str, opponent_id: str, goals_for: int, goals_against: int, league_id: str, round_number: int, season: str,
                        team_cache: Optional[dict] = None, coach_cache: Optional[dict] = None,
                        standings_rows: Optional[list] = None) -> None:
    """team_cache/coach_cache/standings_rows, quando informados (vindos do
    cache de elenco do avanco de dia), evitam releituras de Team/Coach/
    Standings ja carregados para esta mesma rodada. De quebra, remove uma
    leitura de League que nunca era usada aqui."""
    team = (team_cache.get(team_id) if team_cache is not None else None) or await get_in_world(Team, team_id, world_id)
    if not team:
        return
    opponent = (team_cache.get(opponent_id) if team_cache is not None else None) or await get_in_world(Team, opponent_id, world_id)
    coach = ((coach_cache.get(str(team.coach_id)) if coach_cache is not None else None) or await get_in_world(Coach, team.coach_id, world_id)) if team.coach_id else None
    if coach is None:
        await fill_coach_vacancies(world_id, season)
        team = await get_in_world(Team, team_id, world_id)
        coach = await get_in_world(Coach, team.coach_id, world_id) if team and team.coach_id else None
        if not team:
            return

    previous_board = _int_value(team.board_confidence, 60)
    previous_fans = _int_value(team.fan_confidence, 60)
    result = 1 if goals_for > goals_against else 0 if goals_for == goals_against else -1
    if result < 0:
        team.consecutive_losses = int(team.consecutive_losses or 0) + 1
        if team.consecutive_losses >= LOSS_STREAK_ALERT_THRESHOLD and not team.loss_streak_alerted:
            team.loss_streak_alerted = True
            await notify_team(
                team,
                "Sequência de derrotas",
                f"O clube chegou a {team.consecutive_losses} derrotas consecutivas.",
                "loss_streak_warning",
                round_number,
                {"consecutive_losses": team.consecutive_losses},
            )
    else:
        team.consecutive_losses = 0
        team.loss_streak_alerted = False
    fan_delta = 5 if result > 0 else 1 if result == 0 else -5
    if opponent:
        prestige_delta = _int_value(opponent.prestige, 50) - _int_value(team.prestige, 50)
        if result > 0 and prestige_delta >= 15:
            fan_delta += 2
        elif result < 0 and prestige_delta <= -15:
            fan_delta -= 2
    team.fan_confidence = max(0, min(100, previous_fans + fan_delta))

    goal = season_goal(team.division, team.prestige)
    rows = standings_rows if standings_rows is not None else await Standings.find(Standings.league_id == league_id, Standings.world_id == world_id).to_list()
    rows = sorted(rows, key=lambda row: (-(row.points or 0), -(row.goal_difference or 0), -(row.goals_for or 0)))
    position = next((index + 1 for index, row in enumerate(rows) if row.team_id == team_id), len(rows) or 1)
    size = len(rows) or 1
    if goal == "promotion":
        on_target = position <= max(2, round(size * 0.2))
    else:
        on_target = position <= goal_target_position(goal, size)
    board_delta = 1 if on_target else -1

    # Conta so os jogos do treinador atual (tenure): zera quando um novo
    # tecnico assume (fill_coach_vacancies/appoint_user_manager/_fire_manager).
    if coach:
        team.coach_tenure_games = int(team.coach_tenure_games or 0) + 1
        if result > 0:
            team.coach_tenure_wins = int(team.coach_tenure_wins or 0) + 1
    board_delta += max(-2, min(2, round((team.fan_confidence - previous_board) / 20)))
    team.board_confidence = max(0, min(100, previous_board + board_delta))
    team.season_goal = goal

    save = await GameSave.find_one(
        GameSave.world_id == world_id,
        GameSave.manager_employed == True,
        GameSave.manager_team_id == team_id,
    )
    user_manager = bool(coach and coach.is_user_manager and save)
    if save:
        save.manager_goal = goal
        save.manager_board_confidence = team.board_confidence
        save.manager_fan_confidence = team.fan_confidence
        await save.replace()

    grace_active = int(team.coach_grace_games_left or 0) > 0
    if grace_active:
        team.coach_grace_games_left -= 1
    if not grace_active:
        tenure_games = int(team.coach_tenure_games or 0)
        tenure_wins = int(team.coach_tenure_wins or 0)
        win_rate = (tenure_wins / tenure_games) if tenure_games else 1.0
        sack_by_form = (
            tenure_games >= COACH_SACK_MIN_GAMES
            and win_rate <= COACH_SACK_MAX_WIN_RATE
            and not on_target
        )
        if (
            (team.board_confidence < 15 or sack_by_form)
            and coach
            and await coach_move_count(world_id, season, str(coach.id)) < MAX_COACH_MOVES_PER_SEASON
            and await can_fill_coach_vacancy(team, season, {str(coach.id)})
        ):
            await _fire_manager(team, coach, round_number, season)
            await fill_coach_vacancies(world_id, season, {str(coach.id)})
            return
        if team.board_confidence < 30:
            if team.ultimatum_games_left is None:
                team.ultimatum_games_left = 2
                if user_manager:
                    await notify_team(team, "Ultimato da diretoria", "Você tem duas partidas para melhorar a confiança da diretoria.", "manager_ultimatum", round_number)
            else:
                team.ultimatum_games_left = max(0, team.ultimatum_games_left - 1)
                if (
                    team.ultimatum_games_left == 0
                    and coach
                    and await coach_move_count(world_id, season, str(coach.id)) < MAX_COACH_MOVES_PER_SEASON
                    and await can_fill_coach_vacancy(team, season, {str(coach.id)})
                ):
                    await _fire_manager(team, coach, round_number, season)
                    await fill_coach_vacancies(world_id, season, {str(coach.id)})
                    return
        else:
            team.ultimatum_games_left = None

    if user_manager and previous_board >= 45 > team.board_confidence:
        await notify_team(team, "Cobrança da diretoria", "A confiança caiu abaixo de 45. A diretoria espera uma reação.", "manager_warning", round_number)
    await team.replace()



async def backfill_and_review_coach_tenure(world_id: str, season: str) -> list[dict]:
    """Roda no inicio de /advance-day (e antes de simular a partida do
    usuario), avaliando os jogos ja disputados nesta temporada pelo
    treinador atual de cada clube (qualquer liga) e demitindo quem cumprir
    COACH_SACK_MIN_GAMES/COACH_SACK_MAX_WIN_RATE abaixo da meta. Para
    tecnicos que nunca tiveram coach_tenure_* contabilizado (dados
    anteriores a essa regra), faz um backfill a partir das Standings da
    temporada antes de avaliar. Uma unica passada: demissoes sao aplicadas
    em lote e fill_coach_vacancies roda so uma vez no final (evita refazer
    o scan do mundo inteiro a cada demissao)."""
    from models.league import League

    leagues = await League.find(League.world_id == world_id, League.season == season).to_list()
    if not leagues:
        return []

    all_teams = await Team.find(Team.world_id == world_id).to_list()
    teams_by_id = {str(t.id): t for t in all_teams}
    all_coaches = await Coach.find(Coach.world_id == world_id).to_list()
    coaches_by_id = {str(c.id): c for c in all_coaches}
    move_counts = await _season_move_counts(world_id, season)

    to_fire: list[tuple[Team, Coach, dict]] = []
    for league in leagues:
        rows = await Standings.find(Standings.league_id == str(league.id), Standings.world_id == world_id).to_list()
        rows.sort(key=lambda row: (-(row.points or 0), -(row.goal_difference or 0), -(row.goals_for or 0)))
        size = len(rows) or 1
        position_by_team = {row.team_id: index + 1 for index, row in enumerate(rows)}
        standings_by_team = {row.team_id: row for row in rows}

        for team_id in league.teams:
            team = teams_by_id.get(team_id)
            if not team or not team.coach_id:
                continue
            coach = coaches_by_id.get(str(team.coach_id))
            if not coach:
                continue

            if int(team.coach_tenure_games or 0) == 0 and int(team.coach_grace_games_left or 0) == 0:
                standings_row = standings_by_team.get(team_id)
                if standings_row:
                    team.coach_tenure_games = int(standings_row.played or 0)
                    team.coach_tenure_wins = int(standings_row.won or 0)
                    await team.replace()

            games = int(team.coach_tenure_games or 0)
            wins = int(team.coach_tenure_wins or 0)
            if games < COACH_SACK_MIN_GAMES:
                continue
            win_rate = wins / games if games else 1.0
            if win_rate > COACH_SACK_MAX_WIN_RATE:
                continue

            goal = season_goal(team.division, team.prestige)
            position = position_by_team.get(team_id, size)
            if goal == "promotion":
                on_target = position <= max(2, round(size * 0.2))
            else:
                on_target = position <= goal_target_position(goal, size)
            if on_target:
                continue

            if move_counts.get(str(coach.id), 0) >= MAX_COACH_MOVES_PER_SEASON:
                continue
            # (a busca de plano de troca e cara/recursiva e nao e necessaria
            # aqui: fill_coach_vacancies sempre resolve a vaga no final, com
            # fallback para hire_any_available_coach quando nao ha troca.)

            to_fire.append((team, coach, {
                "team_id": team_id, "team_name": team.name, "coach_name": coach.name,
                "games": games, "wins": wins, "win_rate": round(win_rate, 3), "position": position,
            }))

    # Contrata direto um treinador livre (sem a busca recursiva de troca entre
    # clubes, cara/exponencial com muitas vagas simultaneas): a propria regra
    # pede "o treinador livre assume", nao uma cadeia de trocas.
    dismissed = []
    excluded_ids: set[str] = set()
    for team, coach, info in to_fire:
        await _fire_manager(team, coach, 0, season)
        excluded_ids.add(str(coach.id))
        dismissed.append(info)

    for team, coach, info in to_fire:
        team = await get_in_world(Team, info["team_id"], world_id)
        if not team or team.coach_id:
            continue
        new_coach = await hire_available_coach(team, str(coach.id)) or await hire_any_available_coach(team, str(coach.id))
        if not new_coach:
            info["new_coach_name"] = None
            continue
        team.coach_id = str(new_coach.id)
        team.current_formation = str(getattr(new_coach.preferred_formation, "value", new_coach.preferred_formation))
        team.coach_grace_games_left = 3
        team.coach_tenure_games = 0
        team.coach_tenure_wins = 0
        team.ultimatum_games_left = None
        await team.replace()
        new_coach.available = False
        new_coach.is_user_manager = False
        new_coach.unemployed_seasons = 0
        await new_coach.replace()
        await append_coach_history(team, None, new_coach, "coach_hired", 0, season)
        await _broadcast_manager_news(world_id, 0, "Contratação", f"{team.name} anuncia {new_coach.name}.", event_team_id=str(team.id))
        info["new_coach_name"] = new_coach.name

    return dismissed
