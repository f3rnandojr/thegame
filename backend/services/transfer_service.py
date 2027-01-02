from datetime import datetime, timedelta
import os
import random

# Notificacao de proposta CPU x CPU (nenhum dos dois lados e o clube do
# usuario) na caixa de entrada: desligada por padrao. Propostas que envolvem
# o clube do usuario (qualquer lado) continuam sempre, independente disso.
NOTIFY_CPU_TRANSFERS = os.getenv("NOTIFY_CPU_TRANSFERS", "false").lower() == "true"

from beanie import BulkWriter

from models.notification import Notification
from models.player import Player, PlayerStatus
from models.player_stats import PlayerStats
from models.staff import Staff
from models.team import Team
from models.transaction import Transaction
from models.transfer_proposal import TransferProposal
from models.user_team import UserTeam
from models.game_state import GameState
from models.league import League
from services.world_scope import get_in_world
from services.contract_rules import (
    free_agent_offer_score, CONTRACT_LOAN_PRIORITY_MAX_AGE, CONTRACT_GOOD_RATING,
)
from services.europe_lab_service import EUROPE_COUNTRIES
from config import (
    TRANSFER_WINDOWS_EUROPE, TRANSFER_WINDOWS_DEFAULT,
    TRANSFER_BUDGET_BY_PRESTIGE, TRANSFER_BUDGET_SALES_SHARE,
    TRANSFER_LIST_MIN_GAMES_SINCE_ARRIVAL, TRANSFER_LIST_MORAL_VERY_LOW, TRANSFER_LIST_MORAL_LOW,
    TRANSFER_LIST_AGE_MIN, TRANSFER_LIST_USAGE_MAX, TRANSFER_LIST_POSITION_TOP_N_EXEMPT,
    TRANSFER_LIST_RATING_MIN, TRANSFER_LIST_RATING_MIN_GAMES, TRANSFER_LIST_CONTRACT_MONTHS,
    TRANSFER_LIST_SQUAD_TOP_N_EXEMPT, TRANSFER_LIST_MAX_PER_CLUB,
    TRANSFER_LIST_LOAN_AGE_LIMIT,
    TRANSFER_LISTED_ASKING_RATIO, TRANSFER_LISTED_FIRST_OFFER_MIN, TRANSFER_LISTED_FIRST_OFFER_MAX,
    TRANSFER_LISTED_MIN_ACCEPT_RATIO,
)


async def _season_end_date(world_id: str) -> datetime:
    """Fim da temporada do jogo (ano de GameState.current_season), usado no
    loan_end -- antes usava datetime.utcnow().year (hora real), o que fazia o
    retorno do emprestimo no rollover nunca disparar fora do ano corrente real."""
    state = await GameState.find_one(GameState.world_id == world_id)
    year = state.current_season if state else datetime.utcnow().year
    if state and (state.season_start_month, state.season_start_day) != (4, 1):
        # Ancora fora do padrao (save europeu, 1/ago) - fim de temporada vira
        # a volta ao mesmo dia no ano seguinte, nao mais 31/dez fixo.
        return state.season_anchor(year) + timedelta(days=365) - timedelta(days=1)
    return datetime(year, 12, 31)


async def _game_date(world_id: str) -> datetime:
    """Data do calendario do jogo (mesma formula de routes/game_route.py
    _game_current_date), usada nas Transaction de transferencia/emprestimo
    em vez do horario real (datetime.utcnow()) -- ver historico de 'Realizadas'."""
    state = await GameState.find_one(GameState.world_id == world_id)
    if not state:
        return datetime.utcnow()
    season_start_date = state.season_anchor()
    preseason_start_date = season_start_date - timedelta(days=max(0, state.preseason_days - 1))
    return preseason_start_date + timedelta(days=max(0, state.current_day - 1))


async def _season_start_date(world_id: str) -> datetime:
    """Inicio da temporada (mesma formula de _game_date), usado como data de
    chegada default quando Player.joined_team_at nao foi registrado."""
    state = await GameState.find_one(GameState.world_id == world_id)
    if not state:
        return datetime(datetime.utcnow().year, 4, 1)
    return state.season_anchor()


async def _team_match_dates(world_id: str, season: int) -> dict:
    """Datas dos jogos ja disputados por time na temporada (para contar jogos
    desde a chegada do jogador ao clube atual)."""
    leagues = await League.find(League.world_id == world_id, League.season == str(season)).to_list()
    dates: dict[str, list[datetime]] = {}
    for league in leagues:
        for round_item in league.rounds or []:
            for match in round_item.matches or []:
                if not match.played:
                    continue
                dates.setdefault(match.home_team_id, []).append(match.scheduled_date)
                dates.setdefault(match.away_team_id, []).append(match.scheduled_date)
    return dates


def _games_since(team_dates: list, since: datetime) -> int:
    return sum(1 for d in team_dates if d >= since)


def _usage_since_arrival(stats, season: int, since: datetime, games_since: int):
    """(jogos, nota media, uso) considerando so jogos desde a chegada ao clube
    atual -- como joined_team_at marca a troca de time, entradas do
    match_history a partir dessa data ja sao necessariamente pelo clube atual."""
    entries = [
        e for e in (stats.match_history if stats else [])
        if (e.season == season or (e.season is None and e.date.year == season)) and e.date >= since
    ]
    matches = len(entries)
    minutes = sum(int(e.minutes_played or 0) for e in entries)
    rating = (
        sum(float(e.rating or 0) * int(e.minutes_played or 0) for e in entries) / minutes
        if minutes else (sum(float(e.rating or 0) for e in entries) / matches if matches else 0.0)
    )
    usage = min(1.0, minutes / (max(1, games_since) * 90)) if games_since > 0 else 0.0
    return matches, round(rating, 2), usage


def _club_top_n_rank(player: Player, club_roster: list) -> int | None:
    """Posicao (0-indexado) do jogador no elenco do proprio clube, por overall."""
    ranked = sorted(club_roster, key=lambda p: float(p.overall or 0), reverse=True)
    return next((i for i, p in enumerate(ranked) if str(p.id) == str(player.id)), None)


# --- Regras de mercado (compra/venda entre clubes de IA) ---
NEED_MIN_SAME_POSITION = 2
NEED_YOUNG_AGE_LIMIT = 23
ESSENTIAL_ASKING_MULTIPLIER = 1.6
NORMAL_ASKING_MULTIPLIER = 1.1
BUY_OFFER_MAX_RAISES = 2
BUY_OFFER_RAISE_STEP = 0.30
NEW_SIGNING_PROTECTED_SEASONS = 1
MIN_SQUAD_SIZE = 18
MIN_GOALKEEPERS = 2
REPLACEMENT_MAX_OVERALL_GAP = 3

# --- Emprestimos (quem pega, seed automatico, limites, janela) ---
LOAN_MAX_RECEIVED_PER_TEAM = 3
LOAN_MAX_SENT_PER_TEAM = 6
LOAN_SEED_MAX_AGE = 21
LOAN_SEED_EXCLUDE_TOP_N = 3
LOAN_PRESTIGE_GAP = 8
LOAN_OVERALL_TOP_N = 14
LOAN_OVERALL_GAP = 8
LOAN_COLLECTION_DAYS = 3
LOAN_TOP_N_SQUAD = 14
LOAN_MIN_TEAM_GAMES_SINCE_ARRIVAL = 5
LOAN_REEVAL_USAGE_THRESHOLD = 0.40
# Janelas de compra/venda/emprestimo - ver config.TRANSFER_WINDOWS_*
# (mesma janela vale pra emprestimo e pra compra/venda definitiva).

# --- Recusa do jogador por destino (prestige/moral/minutagem) ---
PLAYER_VETERAN_AGE_EXEMPT = 32
PLAYER_CONTRACT_MONTHS_EXEMPT = 6
PLAYER_LOW_MORAL_THRESHOLD = 6.0
PLAYER_LOW_MORAL_RELIEF = 30
PLAYER_LOW_MINUTES_MATCHES = 5
PLAYER_LOW_MINUTES_RELIEF = 20
ESSENTIAL_PRESTIGE_MARGIN = 15
PLAYER_VETERAN_PRESTIGE_RELIEF = 15
PLAYER_SALARY_TOLERANCE = 0.20


class TransferService:
    @staticmethod
    def _transfer_windows_for(is_europe: bool) -> list[tuple[int, int, int, int]]:
        return TRANSFER_WINDOWS_EUROPE if is_europe else TRANSFER_WINDOWS_DEFAULT

    @staticmethod
    def _is_loan_window_open(current_date: datetime, is_europe: bool = False) -> bool:
        """Mesma janela vale pra emprestimo e pra compra/venda definitiva
        (ver _is_transfer_window_open, usado na execucao de compra)."""
        for start_month, start_day, end_month, end_day in TransferService._transfer_windows_for(is_europe):
            start = datetime(current_date.year, start_month, start_day)
            end = datetime(current_date.year, end_month, end_day)
            if start <= current_date <= end:
                return True
        return False

    # Alias - compra/venda definitiva usa a mesma checagem de janela.
    _is_transfer_window_open = _is_loan_window_open

    @staticmethod
    async def next_loan_window_open(world_id: str, is_europe: bool = False) -> datetime | None:
        current = await _game_date(world_id)
        if TransferService._is_loan_window_open(current, is_europe):
            return current
        candidates = []
        for start_month, start_day, _, _ in TransferService._transfer_windows_for(is_europe):
            candidate = datetime(current.year, start_month, start_day)
            if candidate < current:
                candidate = datetime(current.year + 1, start_month, start_day)
            candidates.append(candidate)
        return min(candidates) if candidates else None

    @staticmethod
    def _transfer_window_id(current_date: datetime, is_europe: bool) -> str | None:
        """Identificador da janela aberta nesta data (None se fechada) - usado
        pra recalcular o orcamento de transferencia europeu 1x por janela."""
        for start_month, start_day, end_month, end_day in TransferService._transfer_windows_for(is_europe):
            start = datetime(current_date.year, start_month, start_day)
            end = datetime(current_date.year, end_month, end_day)
            if start <= current_date <= end:
                return f"{start.year}-{start_month:02d}{start_day:02d}"
        return None

    @staticmethod
    def _transfer_budget_base(prestige: int) -> int:
        for min_prestige, amount in TRANSFER_BUDGET_BY_PRESTIGE:
            if prestige >= min_prestige:
                return amount
        return TRANSFER_BUDGET_BY_PRESTIGE[-1][1]

    @staticmethod
    async def refresh_transfer_window_budgets(world_id: str, current_date: datetime) -> None:
        """Recalcula transfer_budget dos clubes europeus 1x por janela (item 4):
        base por prestige + 70% das vendas desde a ultima janela, nunca acima
        do caixa. Clubes fora da Europa (Brasil/America do Sul) nao mudam."""
        window_id = TransferService._transfer_window_id(current_date, is_europe=True)
        if not window_id:
            return
        teams = await Team.find(Team.world_id == world_id).to_list()
        async with BulkWriter() as bw:
            for team in teams:
                if team.country not in EUROPE_COUNTRIES:
                    continue
                base = TransferService._transfer_budget_base(int(team.prestige or 0))
                sales = int(getattr(team.finances, "sales_since_window_reset", 0) or 0)
                budget = base + TRANSFER_BUDGET_SALES_SHARE * sales
                budget = min(budget, int(team.finances.balance or 0))
                team.finances.transfer_budget = max(0, round(budget))
                team.finances.sales_since_window_reset = 0
                await team.replace(bulk_writer=bw)

    @staticmethod
    async def seed_initial_loan_list(world_id: str, exclude_team_id: str | None = None) -> int:
        """Marca ate LOAN_SEED_MAX_AGE anos, fora dos LOAN_SEED_EXCLUDE_TOP_N
        melhores da posicao no proprio elenco, como listed_for_loan=True.
        Aditivo (nunca desmarca) -- a regra de poucos minutos roda em paralelo,
        todo dia, em generate_cpu_market_activity. Nunca lista o time do
        usuario (exclude_team_id)."""
        teams = await Team.find(Team.world_id == world_id).to_list()
        players = await Player.find(
            Player.world_id == world_id,
            Player.status == PlayerStatus.CONTRATADO,
        ).to_list()
        by_team: dict[str, list[Player]] = {}
        for player in players:
            if player.team_id and not player.owner_team_id:
                by_team.setdefault(player.team_id, []).append(player)

        marked = 0
        for team in teams:
            if exclude_team_id and str(team.id) == str(exclude_team_id):
                continue
            roster = by_team.get(str(team.id), [])
            top_n_ids = {
                str(p.id) for p in sorted(roster, key=lambda p: float(p.overall or 0), reverse=True)[:LOAN_TOP_N_SQUAD]
            }
            by_position: dict[str, list[Player]] = {}
            for player in roster:
                by_position.setdefault(TransferService._position_value(player.position), []).append(player)
            for position_players in by_position.values():
                ranked = sorted(position_players, key=lambda p: float(p.overall or 0), reverse=True)
                for player in ranked[LOAN_SEED_EXCLUDE_TOP_N:]:
                    if str(player.id) in top_n_ids:
                        continue
                    if int(player.age or 0) <= LOAN_SEED_MAX_AGE and not player.listed_for_loan and not player.loan_listed_manual and not player.listed_for_transfer:
                        player.listed_for_loan = True
                        await player.replace()
                        marked += 1
        return marked

    @staticmethod
    async def reevaluate_loan_listings(world_id: str, player_ids: list[str] | None = None) -> dict:
        """Retira listed_for_loan de quem entrou no top LOAN_TOP_N_SQUAD do
        elenco ou atingiu LOAN_REEVAL_USAGE_THRESHOLD de uso desde a chegada
        ao clube atual. Roda todo mes e apos transferencia/emprestimo (com
        player_ids restrito ao jogador movido); nunca mexe em quem foi listado
        manualmente (loan_listed_manual)."""
        state = await GameState.find_one(GameState.world_id == world_id)
        season = state.current_season if state else datetime.utcnow().year
        query = {
            "world_id": world_id,
            "listed_for_loan": True,
            "loan_listed_manual": {"$ne": True},
            "owner_team_id": None,
            "status": PlayerStatus.CONTRATADO.value,
        }
        if player_ids:
            from bson import ObjectId
            query["_id"] = {"$in": [ObjectId(pid) for pid in player_ids if ObjectId.is_valid(pid)]}
        listed = await Player.find(query).to_list()
        if not listed:
            return {"removed": 0, "kept": 0}

        team_ids = {p.team_id for p in listed if p.team_id}
        roster_by_team: dict[str, list[Player]] = {}
        for team_id in team_ids:
            roster_by_team[team_id] = await Player.find(
                Player.world_id == world_id, Player.team_id == team_id, Player.owner_team_id == None,
            ).to_list()

        stats_by_player = {
            s.player_id: s
            for s in await PlayerStats.find({
                "world_id": world_id,
                "player_id": {"$in": [str(p.id) for p in listed]},
            }).to_list()
            if s.player_id
        }
        team_match_dates = await _team_match_dates(world_id, season)
        default_arrival = await _season_start_date(world_id)

        removed, kept = 0, 0
        for player in listed:
            club_roster = roster_by_team.get(player.team_id, [])
            rank = _club_top_n_rank(player, club_roster)
            in_top_n = rank is not None and rank < LOAN_TOP_N_SQUAD

            since = player.joined_team_at or default_arrival
            games_since = _games_since(team_match_dates.get(str(player.team_id), []), since)
            _, _, usage = _usage_since_arrival(stats_by_player.get(str(player.id)), season, since, games_since)
            reached_usage = usage >= LOAN_REEVAL_USAGE_THRESHOLD

            if in_top_n or reached_usage:
                player.listed_for_loan = False
                await player.replace()
                removed += 1
            else:
                kept += 1
        return {"removed": removed, "kept": kept}

    @staticmethod
    async def reevaluate_transfer_listings(world_id: str, user_team_id: str | None = None) -> dict:
        """Reavalia listed_for_transfer dos clubes CPU 1x por mes (nunca mexe
        no time do usuario, so ele controla a propria marca). Lista se: moral
        muito baixa (ou baixa 2 meses seguidos), veterano (>22) com pouco uso
        e fora do top-3 da posicao, nota media <6.0 com >=5 jogos, ou contrato
        a <6 meses. Top-14 do elenco so e listado por moral. Menor de 21 que
        bateria criterio vai pra lista de emprestimo, nao de venda."""
        state = await GameState.find_one(GameState.world_id == world_id)
        season = state.current_season if state else datetime.utcnow().year
        teams = await Team.find(Team.world_id == world_id).to_list()
        players = await Player.find(
            Player.world_id == world_id, Player.status == PlayerStatus.CONTRATADO,
        ).to_list()
        by_team: dict[str, list[Player]] = {}
        for p in players:
            if p.team_id and not p.owner_team_id:
                by_team.setdefault(p.team_id, []).append(p)

        stats_by_player = {
            s.player_id: s
            for s in await PlayerStats.find({"world_id": world_id}).to_list()
            if s.player_id
        }
        team_match_dates = await _team_match_dates(world_id, season)
        default_arrival = await _season_start_date(world_id)
        today = await _game_date(world_id)

        listed_count = 0
        removed_count = 0
        reasons_by_league: dict[str, dict[str, int]] = {}

        for team in teams:
            if user_team_id and str(team.id) == str(user_team_id):
                continue  # CPU nunca lista nem retira os jogadores do usuario
            roster = by_team.get(str(team.id), [])
            currently_listed = [p for p in roster if p.listed_for_transfer]
            slots_left = TRANSFER_LIST_MAX_PER_CLUB - len(currently_listed)
            unlisted_gks = sum(
                1 for p in roster
                if TransferService._position_value(p.position) == "GK" and not p.listed_for_transfer
            )

            for player in roster:
                since = player.joined_team_at or default_arrival
                games_since = _games_since(team_match_dates.get(str(team.id), []), since)
                if games_since < TRANSFER_LIST_MIN_GAMES_SINCE_ARRIVAL:
                    continue

                stats = stats_by_player.get(str(player.id))
                season_stats = stats.season_stats if stats else None
                matches_season = int(getattr(season_stats, "matches_played", 0) or 0)
                rating_season = float(getattr(season_stats, "rating_average", 0) or 0)

                moral = float(player.moral or 6.5)
                very_low_moral = moral < TRANSFER_LIST_MORAL_VERY_LOW
                low_moral = moral < TRANSFER_LIST_MORAL_LOW
                player.low_moral_streak = int(player.low_moral_streak or 0) + 1 if low_moral else 0
                moral_flag = very_low_moral or player.low_moral_streak >= 2

                _, _, usage = _usage_since_arrival(stats, season, since, games_since)
                position_rank = TransferService._position_rank(player, roster)
                age_usage_flag = (
                    int(player.age or 0) > TRANSFER_LIST_AGE_MIN
                    and usage < TRANSFER_LIST_USAGE_MAX
                    and (position_rank is None or position_rank >= TRANSFER_LIST_POSITION_TOP_N_EXEMPT)
                )

                rating_flag = matches_season >= TRANSFER_LIST_RATING_MIN_GAMES and rating_season < TRANSFER_LIST_RATING_MIN

                contract_flag = False
                if player.contract_end:
                    end = player.contract_end.replace(tzinfo=None) if player.contract_end.tzinfo else player.contract_end
                    months_left = (end.year - today.year) * 12 + (end.month - today.month)
                    contract_flag = months_left <= TRANSFER_LIST_CONTRACT_MONTHS

                squad_rank = _club_top_n_rank(player, roster)
                in_top14 = squad_rank is not None and squad_rank < TRANSFER_LIST_SQUAD_TOP_N_EXEMPT

                reasons_matched = []
                if moral_flag:
                    reasons_matched.append("moral")
                if age_usage_flag and not in_top14:
                    reasons_matched.append("idade_uso")
                if rating_flag and not in_top14:
                    reasons_matched.append("nota")
                if contract_flag and not in_top14:
                    reasons_matched.append("contrato")

                should_list = bool(reasons_matched)
                await player.replace()  # persiste low_moral_streak mesmo sem mudar a marca

                if not should_list:
                    if player.listed_for_transfer and not player.transfer_listed_manual:
                        player.listed_for_transfer = False
                        await player.replace()
                        removed_count += 1
                    continue

                if player.listed_for_transfer or player.listed_for_loan:
                    continue  # ja listado (venda ou emprestimo) - nao duplica
                if slots_left <= 0:
                    continue
                if len(roster) - len(currently_listed) - 1 < MIN_SQUAD_SIZE:
                    continue
                is_gk = TransferService._position_value(player.position) == "GK"
                if is_gk and unlisted_gks <= MIN_GOALKEEPERS:
                    continue

                if int(player.age or 0) <= TRANSFER_LIST_LOAN_AGE_LIMIT:
                    player.listed_for_loan = True
                else:
                    player.listed_for_transfer = True
                    currently_listed.append(player)
                    slots_left -= 1
                    if is_gk:
                        unlisted_gks -= 1
                await player.replace()
                listed_count += 1
                league = await League.find_one(League.world_id == world_id, League.teams == str(team.id))
                league_name = league.country if league else "?"
                bucket = reasons_by_league.setdefault(league_name, {})
                reason_label = reasons_matched[0]
                bucket[reason_label] = bucket.get(reason_label, 0) + 1

        return {"listed": listed_count, "removed": removed_count, "by_league": reasons_by_league}

    @staticmethod
    def _position_rank(player: Player, roster: list) -> int | None:
        """Posicao (0-indexado) do jogador entre os do mesmo time na MESMA
        posicao exata (nao no grupo posicional inteiro), por overall."""
        position = TransferService._position_value(player.position)
        same_position = [p for p in roster if TransferService._position_value(p.position) == position]
        ranked = sorted(same_position, key=lambda p: float(p.overall or 0), reverse=True)
        return next((i for i, p in enumerate(ranked) if str(p.id) == str(player.id)), None)

    @staticmethod
    async def _close_loan_notifications(proposal: TransferProposal, status: str, message: str):
        notifications = await Notification.find({
            "type": "transfer_offer",
            "payload.proposal_id": str(proposal.id),
            "world_id": proposal.world_id,
        }).to_list()
        for notification in notifications:
            notification.status = status
            notification.content = message
            notification.updated_at = datetime.utcnow()
            await notification.replace()

    @staticmethod
    async def resolve_loan_offers(current_day: int, world_id: str = "legacy") -> list[TransferProposal]:
        """Fecha a janela de coleta (LOAN_COLLECTION_DAYS) das propostas de
        emprestimo de jogadores de clubes de CPU: entre as ofertas recebidas,
        escolhe o destino (mesmo pais com maior prestige; senao, maior
        prestige entre as demais -- sem avaliar titular/reserva) e recusa as
        demais. Propostas para jogadores do usuario ficam com o proprio
        usuario (awaiting_user_decision) e nao entram aqui."""
        proposals = await TransferProposal.find({
            "world_id": world_id,
            "offer_type": "loan",
            "status": "pending",
            "offer_details.loan_offer": True,
            "resolves_at_day": {"$lte": current_day},
        }).to_list()
        if not proposals:
            return []

        groups: dict[str, list[TransferProposal]] = {}
        for proposal in proposals:
            groups.setdefault(proposal.player_id, []).append(proposal)

        resolved: list[TransferProposal] = []
        for player_id, group in groups.items():
            player = await get_in_world(Player, player_id, world_id)
            valid = [
                p for p in group
                if player and player.team_id == p.from_team_id
                and not player.owner_team_id and player.status == PlayerStatus.CONTRATADO
            ]
            if not player or not valid:
                for proposal in group:
                    proposal.status = "refused"
                    proposal.updated_at = datetime.utcnow()
                    await proposal.replace()
                    await TransferService._close_loan_notifications(proposal, "REJECTED", f"{player.name if player else 'Jogador'} nao esta mais disponivel para emprestimo.")
                    resolved.append(proposal)
                continue

            from_team = await get_in_world(Team, player.team_id, world_id)
            candidates = []
            for proposal in valid:
                to_team = await get_in_world(Team, proposal.to_team_id, world_id)
                if to_team:
                    candidates.append((proposal, to_team))
            if not candidates:
                for proposal in group:
                    proposal.status = "refused"
                    proposal.updated_at = datetime.utcnow()
                    await proposal.replace()
                    resolved.append(proposal)
                continue

            same_country = [(p, t) for p, t in candidates if from_team and t.country == from_team.country]
            pool = same_country or candidates
            winner_proposal, winner_team = max(pool, key=lambda item: int(item[1].prestige or 0))

            result_status, result_message = await TransferService._decide_and_apply(winner_proposal, player, from_team, winner_team)
            winner_proposal.status = result_status
            winner_proposal.updated_at = datetime.utcnow()
            await winner_proposal.replace()
            await TransferService._close_loan_notifications(
                winner_proposal, "ACCEPTED" if result_status == "accepted" else "REJECTED", result_message,
            )
            resolved.append(winner_proposal)

            for proposal, to_team in candidates:
                if str(proposal.id) == str(winner_proposal.id):
                    continue
                proposal.status = "refused"
                proposal.updated_at = datetime.utcnow()
                await proposal.replace()
                await TransferService._close_loan_notifications(
                    proposal, "REJECTED", f"{to_team.name} nao conseguiu {player.name}: outro clube levou o emprestimo.",
                )
                resolved.append(proposal)
        return resolved

    @staticmethod
    def _position_value(position) -> str:
        return getattr(position, "value", str(position))

    @staticmethod
    def _position_group(position: str) -> str:
        if position in {"CB", "LB", "RB"}:
            return "defense"
        if position in {"CDM", "CM", "CAM"}:
            return "midfield"
        if position in {"LW", "RW", "ST"}:
            return "attack"
        return "goalkeeper"

    @staticmethod
    def _team_needs_position(
        team: Team,
        roster: list[Player],
        position: str,
        target_overall: float,
        target_age: int | None = None,
        target_potential: float | None = None,
    ) -> bool:
        same_position = [
            player
            for player in roster
            if TransferService._position_value(player.position) == position
        ]
        if len(same_position) < NEED_MIN_SAME_POSITION:
            return True

        best_same_position = max(float(player.overall or 0) for player in same_position)
        if target_overall >= best_same_position:
            return True

        if target_age is not None and target_potential is not None and target_age <= NEED_YOUNG_AGE_LIMIT:
            best_potential = max(float(getattr(player, "potential", 0) or 0) for player in same_position)
            if target_potential > best_potential:
                return True

        return False

    @staticmethod
    def _expected_group_depth(group: str) -> int:
        return {
            "goalkeeper": 2,
            "defense": 7,
            "midfield": 6,
            "attack": 5,
        }.get(group, 4)

    @staticmethod
    def _salary_floor(player: Player) -> int:
        return max(int(player.salary or 0), int((player.market_value or 0) / 1800), 15000)

    @staticmethod
    def _salary_room(team: Team, roster: list[Player]) -> int:
        current_wages = sum(int(player.salary or 0) for player in roster)
        wage_budget = int(team.finances.wage_budget or 0)
        monthly_income = int(team.finances.monthly_income or 0)
        balance = int(team.finances.balance or 0)
        if wage_budget > current_wages:
            return max(0, wage_budget - current_wages)
        return max(0, int(monthly_income * 0.3) + int(balance / 6))

    @staticmethod
    def _club_salary_cap(team: Team, roster: list[Player]) -> int:
        avg_overall = 0.0
        if roster:
            avg_overall = sum(float(player.overall or 0) for player in roster) / len(roster)
        else:
            avg_overall = 67.0

        division_mult = {
            1: 1.8,
            2: 1.0,
            3: 0.7,
        }.get(int(team.division or 2), 0.6)

        balance_component = min(int(team.finances.balance or 0) * 0.18, 450_000)
        income_component = min(int(team.finances.monthly_income or 0) * 0.7, 600_000)
        wage_component = min(int(team.finances.wage_budget or 0) * 0.6, 500_000)
        base_cap = 120_000 + max(0, avg_overall - 65) * 18_000 + balance_component + income_component + wage_component
        return int(base_cap * division_mult)

    @staticmethod
    def _can_absorb_salary(team: Team, salary: int, roster: list[Player]) -> bool:
        if salary <= 0:
            return True
        room = TransferService._salary_room(team, roster)
        salary_cap = TransferService._club_salary_cap(team, roster)
        if room <= 0 or salary_cap <= 0:
            return False
        return salary <= room and salary <= salary_cap * 0.8

    @staticmethod
    def _best_position_overall(roster: list[Player], position: str) -> float:
        same_position = [
            player
            for player in roster
            if TransferService._position_value(player.position) == position
        ]
        if not same_position:
            return 0
        return max(float(player.overall or 0) for player in same_position)

    @staticmethod
    def _has_clear_sporting_path(player: Player, roster: list[Player], margin: int = 3) -> bool:
        position = TransferService._position_value(player.position)
        best_same_position = TransferService._best_position_overall(roster, position)
        if best_same_position <= 0:
            return True
        return float(player.overall or 0) >= best_same_position + margin

    @staticmethod
    def _passes_cpu_interest_filters(player: Player, team: Team, roster: list[Player], salary: int) -> tuple[bool, str]:
        if not TransferService._can_absorb_salary(team, salary, roster):
            return False, "financial_guard"
        if not TransferService._has_clear_sporting_path(player, roster, margin=3):
            return False, "sporting_guard"
        return True, "ok"

    @staticmethod
    def _is_latin_america_market(team: Team | None, player: Player) -> bool:
        # Só olha o país do CLUBE vendedor: é sobre o mercado de onde o
        # jogador está saindo, não sobre a nacionalidade dele. Um brasileiro
        # que já joga numa liga europeia não é uma compra "do mercado latino"
        # quando troca de clube dentro da Europa.
        if not team:
            return False
        country = (team.country or "").lower()
        latin_terms = {
            "brasil", "brazil", "argentina", "uruguay", "uruguai", "paraguay", "paraguai",
            "chile", "colombia", "equador", "ecuador", "peru", "venezuela", "bolivia",
            "mexico", "mÃ©xico", "bra", "arg", "uru", "par", "chi", "col", "ecu", "per",
        }
        return any(term in country for term in latin_terms)

    @staticmethod
    def _is_preferred_external_market(team: Team | None, player: Player) -> bool:
        # Só clubes com rede de scouting conhecida na América Latina (hoje, só
        # o Zenit) tratam um vendedor latino como mercado preferencial; para
        # qualquer outro comprador isso cairia na penalidade de mercado
        # externo normal (ver _serie_a_purchase_score / _market_allowed),
        # senão todo clube europeu "herdava" esse bônus por padrão.
        if not team:
            return False
        name = (team.name or "").lower()
        if "zenit" in name:
            return TransferService._is_latin_america_market(team, player)
        return False

    @staticmethod
    def _serie_a_purchase_score(player: Player, stats: PlayerStats | None, seller: Team | None, buyer: Team) -> float:
        score = float(player.overall or 0)
        if player.age <= 23:
            score += 5
        elif player.age <= 26:
            score += 3
        elif player.age >= 32:
            score -= 3

        if seller and seller.country == buyer.country:
            # Bônus de "garimpo" só faz sentido dentro do mesmo mercado
            # nacional (ex.: Série B revelando jogador para a Série A).
            if seller.division == 2:
                score += 3
            elif seller.division == 1:
                score += 1
        elif seller:
            if TransferService._is_preferred_external_market(seller, player):
                score += 1
            elif TransferService._is_latin_america_market(seller, player):
                # Clube sem pipeline de scouting na América Latina comprando de
                # um clube pequeno de lá: sem motivo real, penaliza bastante.
                score -= 8
            # Outro país europeu: transferência cross-border comum, sem bônus
            # nem penalidade extra além do que já vem das estatísticas.

        if stats:
            s = stats.season_stats
            score += min(10, float(s.rating_average or 0) * 1.2)
            score += min(8, int(s.goals or 0) * 1.2)
            score += min(6, int(s.assists or 0) * 1.0)
            score += min(5, int(s.tackles_completed or 0) / 12)
            score += min(4, int(s.passes_completed or 0) / 180)
            if int(s.matches_played or 0) >= 3 and float(s.rating_average or 0) >= 6.6:
                score += 4
            if int(s.minutes_played or 0) >= 270:
                score += 2

        return score

    @staticmethod
    def _cpu_transfer_offer_value(player: Player, buyer: Team, seller: Team | None, score: float) -> int:
        market_value = int(player.market_value or 0)
        if market_value <= 0:
            market_value = max(500_000, int(float(player.overall or 0) * 60_000))
        multiplier = 0.85 + random.random() * 0.28
        if seller and seller.division == 2 and (buyer.division or 2) == 1:
            multiplier += 0.06
        if score >= 85:
            multiplier += 0.08
        return round(market_value * multiplier)

    @staticmethod
    async def _get_team_scout(team: Team) -> Staff:
        scout = await Staff.find_one(Staff.team_id == str(team.id), Staff.role == "scout", Staff.world_id == team.world_id)
        if scout:
            return scout
        return Staff(world_id=team.world_id, team_id=str(team.id), role="scout", judgement=55, negotiation=55)

    @staticmethod
    def _transfer_profile(team: Team) -> dict:
        profile = getattr(team, "transfer_profile", None)
        if not profile:
            return {"philosophy": "balanced", "preferred_market": ["domestic", "latam", "europe"], "priorities": []}
        data = profile.dict() if hasattr(profile, "dict") else dict(profile)
        raw_priorities = data.get("priorities") or []
        priorities = [
            p if isinstance(p, dict) else (p.dict() if hasattr(p, "dict") else dict(p))
            for p in raw_priorities
        ]
        return {
            "philosophy": data.get("philosophy") or "balanced",
            "preferred_market": data.get("preferred_market") or ["domestic", "latam", "europe"],
            "priorities": priorities,
        }

    @staticmethod
    def _select_priority(profile: dict) -> dict | None:
        priorities = profile.get("priorities") or []
        if not priorities:
            return None
        weights = [float(p.get("weight") or 1.0) for p in priorities]
        return random.choices(priorities, weights=weights, k=1)[0]

    @staticmethod
    def _apply_priority_filter(candidates: list, priority: dict | None) -> list:
        if not priority:
            return candidates
        min_age = int(priority.get("min_age") or 0)
        min_ovr = int(priority.get("min_ovr") or 0)
        filtered = [
            p for p in candidates
            if (not min_age or int(p.age or 0) >= min_age)
            and (not min_ovr or float(p.overall or 0) >= min_ovr)
        ]
        return filtered if filtered else candidates

    @staticmethod
    def _position_need_scores(roster: list[Player]) -> dict[str, float]:
        positions = ["GK", "CB", "LB", "RB", "CDM", "CM", "CAM", "LW", "RW", "ST"]
        scores = {}
        for position in positions:
            same_position = [p for p in roster if TransferService._position_value(p.position) == position]
            group = TransferService._position_group(position)
            same_group = [
                p for p in roster
                if TransferService._position_group(TransferService._position_value(p.position)) == group
            ]
            best = max((float(p.overall or 0) for p in same_position), default=0)
            depth_target = {"goalkeeper": 2, "defense": 7, "midfield": 6, "attack": 5}.get(group, 4)
            depth_gap = max(0, depth_target - len(same_group))
            scores[position] = (80 - best) + (depth_gap * 4)
        return scores

    @staticmethod
    def _primary_need_position(roster: list[Player]) -> str:
        scores = TransferService._position_need_scores(roster)
        return max(scores.items(), key=lambda item: item[1])[0]

    @staticmethod
    def _market_allowed(profile: dict, buyer: Team, seller: Team | None, player: Player) -> bool:
        markets = set(profile.get("preferred_market") or ["domestic", "latam"])
        if not seller:
            return "free_agent" in markets or "domestic" in markets
        if str(seller.country or "").lower() == str(buyer.country or "").lower():
            return "domestic" in markets
        if TransferService._is_preferred_external_market(seller, player):
            return "latam" in markets
        return "europe" in markets or "external" in markets

    @staticmethod
    def _passes_profile_filter(player: Player, stats: PlayerStats | None, seller: Team | None, buyer: Team, profile: dict) -> bool:
        philosophy = profile.get("philosophy") or "balanced"
        if not TransferService._market_allowed(profile, buyer, seller, player):
            return False
        if philosophy == "youth_development":
            return int(player.age or 99) <= 23 or int(player.potential or 0) >= int(player.overall or 0) + 5
        if philosophy == "win_now":
            return float(player.overall or 0) >= 72
        if philosophy == "bargain_hunter":
            current_year = datetime.utcnow().year
            return bool(player.contract_end and player.contract_end.year <= current_year + 1) or (seller and seller.division == 2)
        return True

    @staticmethod
    def _is_in_good_form(player: Player, stats: PlayerStats | None) -> bool:
        if not stats:
            return True
        s = stats.season_stats
        if int(s.matches_played or 0) >= 2 and float(s.rating_average or 0) < 6.0:
            return False
        if int(s.matches_played or 0) >= 3 and int(s.minutes_played or 0) < 120:
            return False
        return True

    @staticmethod
    def _scouting_score(player: Player, stats: PlayerStats | None, seller: Team | None, buyer: Team, profile: dict, full_analysis: bool) -> float:
        if full_analysis:
            return TransferService._serie_a_purchase_score(player, stats, seller, buyer)
        score = float(player.overall or 0)
        if profile.get("philosophy") == "youth_development" and int(player.age or 99) <= 23:
            score += 4
        if profile.get("philosophy") == "win_now":
            score += 2
        return score

    @staticmethod
    def _negotiated_offer_value(player: Player, buyer: Team, seller: Team | None, score: float, scout: Staff, full_analysis: bool) -> int:
        base = TransferService._cpu_transfer_offer_value(player, buyer, seller, score)
        negotiation = max(0, min(100, int(scout.negotiation or 55)))
        if full_analysis:
            multiplier = 1.08 - (negotiation / 100 * 0.18)
        else:
            multiplier = 1.18 + ((100 - negotiation) / 100 * 0.22)
        return round(base * multiplier)

    @staticmethod
    async def _proposal_exists(player_id: str, team_id: str, world_id: str = "legacy", active_only: bool = True) -> bool:
        query = {
            "player_id": player_id,
            "to_team_id": team_id,
            "world_id": world_id,
        }
        if active_only:
            query["status"] = {"$in": ["pending", "awaiting_user_review"]}
        existing = await TransferProposal.find_one(query)
        return existing is not None

    @staticmethod
    async def _player_has_active_proposal(player_id: str, world_id: str = "legacy") -> bool:
        existing = await TransferProposal.find_one({
            "player_id": player_id,
            "world_id": world_id,
            "status": {"$in": ["pending", "awaiting_user_review", "awaiting_user_decision"]},
        })
        return existing is not None

    @staticmethod
    def _cpu_offer_salary(player: Player, team: Team, strong_need: bool = False) -> int:
        base_salary = TransferService._salary_floor(player)
        division_bonus = 1.08 if (team.division or 2) == 1 else 0.98
        need_bonus = 1.12 if strong_need else 1.0
        variance = 0.96 + random.random() * 0.18
        return round(base_salary * division_bonus * need_bonus * variance)

    @staticmethod
    async def _create_pending_offer_notifications(proposal: TransferProposal, current_day: int):
        world_id = proposal.world_id
        player = await get_in_world(Player, proposal.player_id, world_id)
        if not player:
            return

        if not NOTIFY_CPU_TRANSFERS:
            user_team = await UserTeam.find_one(UserTeam.world_id == world_id)
            user_team_id = str(user_team.team_id) if user_team else None
            involves_user = user_team_id and user_team_id in (str(proposal.from_team_id or ""), str(proposal.to_team_id or ""))
            if not involves_user:
                return

        from_team = await get_in_world(Team, proposal.from_team_id, world_id) if proposal.from_team_id else None
        to_team = await get_in_world(Team, proposal.to_team_id, world_id) if proposal.to_team_id else None
        team_ids = {proposal.from_team_id, proposal.to_team_id}

        for team_id in team_ids:
            if not team_id:
                continue

            existing = await Notification.find_one({
                "team_id": team_id,
                "type": "transfer_offer",
                "payload.proposal_id": str(proposal.id),
                "world_id": world_id,
            })
            if existing:
                continue

            viewer_team = from_team if str(team_id) == str(proposal.from_team_id) else to_team
            is_seller_side = str(team_id) == str(proposal.from_team_id)
            title = (
                f"Proposta recebida: {player.name}"
                if is_seller_side
                else f"Oferta em andamento: {player.name}"
            )
            content = (
                f"{to_team.name if to_team else 'Um clube'} enviou uma proposta para {player.name} "
                f"em {('emprestimo' if proposal.offer_type == 'loan' else 'compra' if proposal.offer_type == 'buy' else 'contrato')}."
                if is_seller_side
                else f"Seu clube estuda uma proposta para {player.name} junto a {from_team.name if from_team else 'clube parceiro'} ."
            )

            payload = {
                "proposal_id": str(proposal.id),
                "player_id": str(player.id),
                "player_name": player.name,
                "from_team_id": proposal.from_team_id,
                "from_team_name": from_team.name if from_team else "Agente livre",
                "to_team_id": proposal.to_team_id,
                "to_team_name": to_team.name if to_team else "Clube interessado",
                "offer_type": proposal.offer_type,
                "offer_details": proposal.offer_details,
                "offered_value": (proposal.offer_details or {}).get("offered_value", 0),
                "offered_salary": (proposal.offer_details or {}).get("offered_salary", 0),
                "contract_duration_years": (proposal.offer_details or {}).get("contract_duration_years", 0),
                "created_at_day": proposal.created_at_day,
                "resolves_at_day": proposal.resolves_at_day,
                "viewer_team_id": str(team_id),
                "viewer_side": "seller" if is_seller_side else "buyer",
            }
            notification = Notification(
                team_id=str(team_id),
                title=title,
                content=content,
                type="transfer_offer",
                status="PENDING",
                created_at_round=current_day,
                expires_at_round=proposal.resolves_at_day,
                payload=payload,
                world_id=world_id,
            )
            await notification.insert()

    @staticmethod
    async def generate_cpu_market_activity(current_day: int, max_new_proposals: int = 8, world_id: str = "legacy", country: str | None = None,
                                            world_teams: list | None = None, world_players: list | None = None,
                                            world_stats: dict | None = None) -> list[TransferProposal]:
        """world_teams/world_players/world_stats, quando informados, evitam
        recarregar TODO o mundo (times+jogadores+stats) a cada pais do loop
        do avanco de dia - o chamador carrega uma vez e reaproveita."""
        teams = world_teams if world_teams is not None else await Team.find(Team.world_id == world_id).to_list()
        teams_by_id_for_country = {str(team.id): team for team in teams}

        # Busca TODAS as propostas ativas do mundo de uma vez (uma query) em vez
        # de uma query por candidato (_proposal_exists/_player_has_active_proposal
        # antes faziam N+1 round-trips ao Mongo — o gargalo real do avanço de dia).
        all_active_proposals = await TransferProposal.find({
            "world_id": world_id,
            "status": {"$in": ["pending", "awaiting_user_review", "awaiting_user_decision"]},
        }).to_list()
        proposal_exists_pairs = {
            (p.player_id, p.to_team_id)
            for p in all_active_proposals
            if p.status in ("pending", "awaiting_user_review")
        }
        player_has_active_proposal_ids = {p.player_id for p in all_active_proposals}

        def _proposal_exists_fast(player_id: str, team_id: str) -> bool:
            return (player_id, team_id) in proposal_exists_pairs

        def _player_has_active_proposal_fast(player_id: str) -> bool:
            return player_id in player_has_active_proposal_ids

        existing_pending = [p for p in all_active_proposals if p.status in ("pending", "awaiting_user_review") and (p.offer_details or {}).get("cpu_initiated")]
        if country is not None:
            # Cada mercado nacional (ex.: as 5 ligas europeias) tem sua própria
            # cota, senão o primeiro país simulado consome o limite de todos.
            existing_pending = [
                proposal for proposal in existing_pending
                if country in (
                    getattr(teams_by_id_for_country.get(proposal.from_team_id), "country", None),
                    getattr(teams_by_id_for_country.get(proposal.to_team_id), "country", None),
                )
            ]
        if len(existing_pending) >= max_new_proposals:
            return []

        user_team = await UserTeam.find_one(UserTeam.world_id == world_id)
        user_team_id = user_team.team_id if user_team else None
        user_team_model = await get_in_world(Team, user_team_id, world_id) if user_team_id else None
        market_country = country or (user_team_model.country if user_team_model else "Brasil")
        # Compra/venda definitiva (de jogador contratado) so roda dentro da
        # janela deste mercado; agente livre fica de fora (contrata em
        # qualquer data) e emprestimo ja tem sua propria checagem mais abaixo.
        buy_window_open = TransferService._is_transfer_window_open(await _game_date(world_id), market_country in EUROPE_COUNTRIES)
        # Fora do mercado do próprio país do usuário (`country` explícito), o
        # time dele não existe nesse mercado, então não há exclusão a fazer.
        excluded_team_id = str(user_team_id) if (country is None or (user_team_model and user_team_model.country == country)) else None
        cpu_teams = [
            team
            for team in teams
            if str(team.id) != excluded_team_id and (team.country or market_country) == market_country
        ]
        players = world_players if world_players is not None else [
            player for player in await Player.find(Player.world_id == world_id).to_list()
            if not player.is_retired
        ]
        game_state = await GameState.find_one(GameState.world_id == world_id)
        market_season = int(game_state.current_season) if game_state else datetime.utcnow().year

        # Idem: compras aceitas nesta temporada, buscadas de uma vez (evita 1
        # query por candidato x comprador dentro do loop de score da Serie A).
        recently_acquired_pairs = {
            (p.player_id, p.to_team_id)
            for p in await TransferProposal.find({
                "world_id": world_id,
                "offer_type": "buy",
                "status": "accepted",
                "offer_details.season": market_season,
            }).to_list()
        }

        def _recently_acquired_fast(player: Player) -> bool:
            if not player.team_id:
                return False
            return (str(player.id), player.team_id) in recently_acquired_pairs

        free_agents = [
            player
            for player in players
            if player.status == PlayerStatus.LIVRE and player.team_id is None
        ]
        if not cpu_teams or not players:
            return []

        players_by_team: dict[str, list[Player]] = {}
        for player in players:
            if player.team_id:
                players_by_team.setdefault(player.team_id, []).append(player)
        teams_by_id = {str(team.id): team for team in teams}
        stats_by_player_id = world_stats if world_stats is not None else {
            stats.player_id: stats
            for stats in await PlayerStats.find(PlayerStats.world_id == world_id).to_list()
            if stats.player_id
        }
        team_match_dates = await _team_match_dates(world_id, market_season)
        default_arrival = await _season_start_date(world_id)
        for player in players:
            if (
                player.team_id and str(player.team_id) != str(user_team_id or "")
                and not player.listed_for_loan and not player.loan_listed_manual and not player.listed_for_transfer
            ):
                club_roster = players_by_team.get(player.team_id, [])
                rank = _club_top_n_rank(player, club_roster)
                if rank is not None and rank < LOAN_TOP_N_SQUAD:
                    continue
                since = player.joined_team_at or default_arrival
                games_since = _games_since(team_match_dates.get(str(player.team_id), []), since)
                if games_since < LOAN_MIN_TEAM_GAMES_SINCE_ARRIVAL:
                    continue
                if int(player.age or 0) > CONTRACT_LOAN_PRIORITY_MAX_AGE:
                    continue
                matches, rating, usage = _usage_since_arrival(
                    stats_by_player_id.get(str(player.id)), market_season, since, games_since,
                )
                low_minutes = usage < LOAN_REEVAL_USAGE_THRESHOLD
                good_enough = rating >= CONTRACT_GOOD_RATING if matches > 0 else True
                if low_minutes and good_enough:
                    player.listed_for_loan = True
                    await player.replace()

        free_agents.sort(key=lambda player: float(player.overall or 0), reverse=True)
        cpu_teams.sort(key=lambda team: (team.division or 99, -(team.prestige or 0), team.name))
        available_slots = max_new_proposals - len(existing_pending)
        free_agent_slots = max(2, available_slots // 2)
        created = []
        used_pairs = set()
        for team in cpu_teams:
            if len(created) >= free_agent_slots:
                break

            roster = players_by_team.get(str(team.id), [])
            profile = TransferService._transfer_profile(team)
            selected_priority = TransferService._select_priority(profile)
            scout = await TransferService._get_team_scout(team)
            full_analysis = random.random() * 100 <= max(0, min(100, int(scout.judgement or 55)))
            candidates = [
                player
                for player in free_agents
                if (getattr(player, "market_status", None) != "seeking_serie_b" or int(team.division or 0) == 2)
                if TransferService._passes_profile_filter(player, stats_by_player_id.get(str(player.id)), None, team, profile)
                if TransferService._team_needs_position(
                    team,
                    roster,
                    TransferService._position_value(player.position),
                    float(player.overall or 0),
                )
                and (not full_analysis or TransferService._is_in_good_form(player, stats_by_player_id.get(str(player.id))))
            ]
            candidates = TransferService._apply_priority_filter(candidates, selected_priority)
            if not candidates:
                continue

            ptype = (selected_priority or {}).get("type") or ""
            if ptype == "veteran_star":
                candidates.sort(
                    key=lambda player: (
                        0 if getattr(player, "market_status", None) == "transfer_listed_by_player" else 1,
                        -TransferService._scouting_score(player, stats_by_player_id.get(str(player.id)), None, team, profile, full_analysis),
                    )
                )
            else:
                candidates.sort(
                    key=lambda player: (
                        TransferService._team_needs_position(
                            team,
                            roster,
                            TransferService._position_value(player.position),
                            float(player.overall or 0),
                        ),
                        TransferService._scouting_score(player, stats_by_player_id.get(str(player.id)), None, team, profile, full_analysis),
                        -(TransferService._salary_floor(player)),
                    ),
                    reverse=True,
                )
            selected = None
            selected_salary = 0
            selected_guard_reason = "ok"
            for candidate in candidates:
                player_id = str(candidate.id)
                team_id = str(team.id)
                if (
                    (player_id, team_id) in used_pairs
                    or _proposal_exists_fast(player_id, team_id)
                ):
                    continue
                salary = TransferService._cpu_offer_salary(candidate, team, strong_need=True)
                passes_filters, guard_reason = TransferService._passes_cpu_interest_filters(candidate, team, roster, salary)
                if passes_filters:
                    selected = candidate
                    selected_salary = salary
                    selected_guard_reason = guard_reason
                    break

            if not selected:
                continue
            player = selected
            player_id = str(player.id)
            team_id = str(team.id)
            used_pairs.add((player_id, team_id))
            proposal = TransferProposal(
                world_id=world_id,
                player_id=player_id,
                from_team_id=None,
                to_team_id=team_id,
                offer_type="free_agent",
                status="pending",
                offer_details={
                    "offered_value": 0,
                    "offered_salary": selected_salary,
                    "contract_duration_years": random.randint(1, 3),
                    "cpu_initiated": True,
                    "season": market_season,
                    "need_position": TransferService._position_value(player.position),
                    "need_reason": "free_agent_full_scouting" if full_analysis else "free_agent_bagre_flop_risk",
                    "scout_judgement": scout.judgement,
                    "scout_negotiation": scout.negotiation,
                    "scout_full_analysis": full_analysis,
                    "transfer_philosophy": profile.get("philosophy"),
                    "preferred_market": profile.get("preferred_market"),
                    "guard_result": selected_guard_reason,
                },
                created_at_day=current_day,
                resolves_at_day=current_day + 2,
            )
            await proposal.insert()
            await TransferService._create_pending_offer_notifications(proposal, current_day)
            created.append(proposal)

        serie_a_buyers = [team for team in cpu_teams if (team.division or 2) == 1]
        transfer_candidates = [
            player
            for player in players
            if player.team_id
            and player.team_id != str(user_team_id)
            and player.status == PlayerStatus.CONTRATADO
            and not player.owner_team_id
            and not player.is_retired
        ]

        for team in serie_a_buyers:
            if not buy_window_open:
                continue
            roster = players_by_team.get(str(team.id), [])
            profile = TransferService._transfer_profile(team)
            selected_priority = TransferService._select_priority(profile)
            scout = await TransferService._get_team_scout(team)
            need_scores = TransferService._position_need_scores(roster)
            need_position = TransferService._primary_need_position(roster)
            full_analysis = random.random() * 100 <= max(0, min(100, int(scout.judgement or 55)))
            ptype = (selected_priority or {}).get("type") or ""
            priority_min_age = int((selected_priority or {}).get("min_age") or 0)
            priority_min_ovr = int((selected_priority or {}).get("min_ovr") or 0)
            scored_candidates = []
            for player in transfer_candidates:
                seller = teams_by_id.get(player.team_id)
                if not seller or str(seller.id) == str(team.id):
                    continue
                stats = stats_by_player_id.get(str(player.id))
                if not TransferService._passes_profile_filter(player, stats, seller, team, profile):
                    continue
                # Listado pra venda atrai proposta mesmo sem o comprador
                # precisar da posicao; nao listado so recebe se precisar.
                if not player.listed_for_transfer and not TransferService._team_needs_position(
                    team,
                    roster,
                    TransferService._position_value(player.position),
                    float(player.overall or 0),
                    int(player.age or 0),
                    float(getattr(player, "potential", 0) or 0),
                ):
                    continue
                if _recently_acquired_fast(player):
                    continue

                if full_analysis and not TransferService._is_in_good_form(player, stats):
                    continue
                if priority_min_age and int(player.age or 0) < priority_min_age:
                    continue
                if priority_min_ovr and float(player.overall or 0) < priority_min_ovr:
                    continue

                score = TransferService._scouting_score(player, stats, seller, team, profile, full_analysis)
                position = TransferService._position_value(player.position)
                score += min(8, need_scores.get(position, 0) / 5)
                if position == need_position:
                    score += 4
                if ptype == "veteran_star" and getattr(player, "market_status", None) == "transfer_listed_by_player":
                    score += 15
                if player.listed_for_transfer:
                    score += 10

                if seller.division == 2 and (stats and stats.season_stats.matches_played >= 2):
                    minimum_score = 76 if full_analysis else 74
                elif seller.division == 2:
                    minimum_score = 78 if full_analysis else 75
                elif seller.division == 1:
                    minimum_score = 80 if full_analysis else 78
                else:
                    minimum_score = 79 if full_analysis else 76
                if score < minimum_score:
                    continue
                scored_candidates.append((score, player, seller, stats))

            scored_candidates.sort(key=lambda item: item[0], reverse=True)
            used_player_ids = {pair[0] for pair in used_pairs}
            for score, player, seller, stats in scored_candidates[:12]:
                player_id = str(player.id)
                team_id = str(team.id)
                if (
                    (player_id, team_id) in used_pairs
                    or player_id in used_player_ids
                    or _proposal_exists_fast(player_id, team_id)
                    or _player_has_active_proposal_fast(player_id)
                ):
                    continue

                is_essential = not player.listed_for_transfer and await TransferService._is_essential_player(player, seller)
                market_value = max(1, int(player.market_value or 0))
                if player.listed_for_transfer:
                    # Pedido do vendedor = 95% do valor; 1a oferta sorteada
                    # entre 80% e 90%, sobe nas contrapropostas ate o pedido.
                    asking_price = round(market_value * TRANSFER_LISTED_ASKING_RATIO)
                    offered_value = round(market_value * random.uniform(
                        TRANSFER_LISTED_FIRST_OFFER_MIN, TRANSFER_LISTED_FIRST_OFFER_MAX,
                    ))
                else:
                    asking_price = round(market_value * (ESSENTIAL_ASKING_MULTIPLIER if is_essential else NORMAL_ASKING_MULTIPLIER))
                    offered_value = market_value
                for _ in range(BUY_OFFER_MAX_RAISES):
                    if offered_value >= asking_price:
                        break
                    offered_value = round(offered_value * (1 + BUY_OFFER_RAISE_STEP))
                if player.listed_for_transfer:
                    offered_value = min(offered_value, asking_price)
                salary = TransferService._cpu_offer_salary(player, team, strong_need=True)
                if int(team.finances.balance or 0) < offered_value:
                    continue
                passes_filters, guard_reason = TransferService._passes_cpu_interest_filters(player, team, roster, salary)
                if not passes_filters:
                    continue

                proposal = TransferProposal(
                    world_id=world_id,
                    player_id=player_id,
                    from_team_id=str(seller.id),
                    to_team_id=team_id,
                    offer_type="buy",
                    status="pending",
                    offer_details={
                        "offered_value": offered_value,
                        "asking_price": asking_price,
                        "is_essential": is_essential,
                        "offered_salary": salary,
                        "contract_duration_years": random.randint(2, 4),
                        "cpu_initiated": True,
                        "season": market_season,
                        "need_position": TransferService._position_value(player.position),
                        "need_reason": "serie_a_full_scouting" if full_analysis else "serie_a_bagre_flop_risk",
                        "scouting_score": round(score, 2),
                        "scout_judgement": scout.judgement,
                        "scout_negotiation": scout.negotiation,
                        "scout_full_analysis": full_analysis,
                        "transfer_philosophy": profile.get("philosophy"),
                        "preferred_market": profile.get("preferred_market"),
                        "seller_division": seller.division,
                        "matches_played": stats.season_stats.matches_played if stats else 0,
                        "rating_average": stats.season_stats.rating_average if stats else 0,
                        "guard_result": guard_reason,
                    },
                    created_at_day=current_day,
                    resolves_at_day=current_day + 3,
                )
                await proposal.insert()
                await TransferService._create_pending_offer_notifications(proposal, current_day)
                created.append(proposal)
                used_pairs.add((player_id, team_id))
                break

        market_is_europe = market_country in EUROPE_COUNTRIES
        if TransferService._is_loan_window_open(await _game_date(world_id), market_is_europe):
            # Dentro do mesmo mercado continental (Europa ou nao), clubes de
            # outros paises tambem podem pegar emprestado -- nao so do pais
            # do dono.
            continental_teams = [
                t for t in teams
                if str(t.id) != str(user_team_id or "")
                and ((t.country in EUROPE_COUNTRIES) == market_is_europe)
            ]
            received_counts: dict[str, int] = {}
            sent_counts: dict[str, int] = {}
            for player in players:
                if player.owner_team_id:
                    sent_counts[player.owner_team_id] = sent_counts.get(player.owner_team_id, 0) + 1
                    if player.team_id:
                        received_counts[player.team_id] = received_counts.get(player.team_id, 0) + 1

            existing_loan_deadlines: dict[str, int] = {}
            for proposal in all_active_proposals:
                if proposal.offer_type == "loan" and (proposal.offer_details or {}).get("loan_offer"):
                    existing_loan_deadlines[proposal.player_id] = min(
                        existing_loan_deadlines.get(proposal.player_id, proposal.resolves_at_day),
                        proposal.resolves_at_day,
                    )

            loan_candidates = [
                player
                for player in players
                if player.team_id
                and player.listed_for_loan
                and player.status == PlayerStatus.CONTRATADO
                and not player.owner_team_id
            ]
            random.shuffle(loan_candidates)

            for player in loan_candidates:
                if len(created) >= available_slots:
                    break
                owner_team = next((candidate for candidate in teams if str(candidate.id) == player.team_id), None)
                if not owner_team or (owner_team.country or market_country) != market_country:
                    continue
                owner_roster = players_by_team.get(str(player.team_id), [])
                if len(owner_roster) - 1 < MIN_SQUAD_SIZE:
                    continue
                if TransferService._position_value(player.position) == "GK":
                    owner_goalkeepers = [p for p in owner_roster if TransferService._position_value(p.position) == "GK"]
                    if len(owner_goalkeepers) - 1 < MIN_GOALKEEPERS:
                        continue
                if sent_counts.get(str(player.team_id), 0) >= LOAN_MAX_SENT_PER_TEAM:
                    continue

                player_id = str(player.id)
                is_user_owner = str(owner_team.id) == str(user_team_id)
                deadline = existing_loan_deadlines.get(player_id, current_day + LOAN_COLLECTION_DAYS)

                for team in continental_teams:
                    if len(created) >= available_slots:
                        break
                    team_id = str(team.id)
                    if team_id == str(player.team_id):
                        continue
                    if received_counts.get(team_id, 0) >= LOAN_MAX_RECEIVED_PER_TEAM:
                        continue
                    if int(team.prestige or 0) > int(owner_team.prestige or 0) - LOAN_PRESTIGE_GAP:
                        continue
                    if (player_id, team_id) in used_pairs or _proposal_exists_fast(player_id, team_id):
                        continue

                    roster = players_by_team.get(team_id, [])
                    top14 = sorted((float(p.overall or 0) for p in roster), reverse=True)[:LOAN_OVERALL_TOP_N]
                    avg_top14 = sum(top14) / len(top14) if top14 else 0.0
                    if float(player.overall or 0) < avg_top14 - LOAN_OVERALL_GAP:
                        continue

                    salary = int(player.salary or 0)
                    if not TransferService._can_absorb_salary(team, salary, roster):
                        continue

                    proposal = TransferProposal(
                        world_id=world_id,
                        player_id=player_id,
                        from_team_id=str(owner_team.id),
                        to_team_id=team_id,
                        offer_type="loan",
                        status="awaiting_user_decision" if is_user_owner else "pending",
                        offer_details={
                            "offered_value": 0,
                            "offered_salary": salary,
                            "salary_share": 1.0,
                            "contract_duration_years": 0,
                            "cpu_initiated": True,
                            "loan_offer": True,
                            "season": market_season,
                            "need_position": TransferService._position_value(player.position),
                        },
                        created_at_day=current_day,
                        resolves_at_day=deadline if not is_user_owner else current_day + 10,
                    )
                    await proposal.insert()
                    await TransferService._create_pending_offer_notifications(proposal, current_day)
                    created.append(proposal)
                    used_pairs.add((player_id, team_id))
                    received_counts[team_id] = received_counts.get(team_id, 0) + 1

        return created

    @staticmethod
    async def _add_player_to_team(player: Player, team: Team):
        player_id = str(player.id)
        if player_id not in team.starter_ids and player_id not in team.bench_ids:
            team.bench_ids.append(player_id)
        await team.replace()

    @staticmethod
    async def _remove_player_from_team(player_id: str, team: Team):
        team.starter_ids = [pid for pid in team.starter_ids if pid != player_id]
        team.bench_ids = [pid for pid in team.bench_ids if pid != player_id]
        await team.replace()

    @staticmethod
    async def _is_essential_player(player: Player, team: Team) -> bool:
        player_id = str(player.id)
        if player_id in team.starter_ids:
            return True

        teammates = await Player.find(Player.team_id == str(team.id), Player.world_id == team.world_id).to_list()
        if not teammates:
            return False

        sorted_team = sorted(teammates, key=lambda p: int(p.overall or 0), reverse=True)
        top_ids = {str(p.id) for p in sorted_team[:11]}
        if player_id in top_ids:
            return True

        position = TransferService._position_value(player.position)
        group = TransferService._position_group(position)
        same_group = [
            teammate
            for teammate in teammates
            if TransferService._position_group(TransferService._position_value(teammate.position)) == group
        ]
        same_group.sort(key=lambda p: float(p.overall or 0), reverse=True)
        group_ids = [str(p.id) for p in same_group]
        if player_id in set(group_ids[: max(2, TransferService._expected_group_depth(group) // 2)]):
            return True

        player_overall = float(player.overall or 0)
        good_cover = [
            teammate
            for teammate in same_group
            if str(teammate.id) != player_id and float(teammate.overall or 0) >= player_overall - 2
        ]
        if len(good_cover) < TransferService._expected_group_depth(group):
            return True

        same_position = [
            teammate
            for teammate in teammates
            if TransferService._position_value(teammate.position) == position
        ]
        position_cover = [
            teammate
            for teammate in same_position
            if str(teammate.id) != player_id and float(teammate.overall or 0) >= player_overall - 3
        ]
        return len(position_cover) < 2

    @staticmethod
    async def _recently_acquired(player: Player, world_id: str, current_season: int) -> bool:
        """Jogador comprado pelo clube atual nesta mesma temporada: protegido por
        NEW_SIGNING_PROTECTED_SEASONS, nao pode ser revendido ainda."""
        if not player.team_id:
            return False
        existing = await TransferProposal.find_one({
            "world_id": world_id,
            "player_id": str(player.id),
            "to_team_id": player.team_id,
            "offer_type": "buy",
            "status": "accepted",
            "offer_details.season": current_season,
        })
        return existing is not None

    @staticmethod
    async def _ensure_replacement(seller: Team, departed_player: Player, world_id: str) -> dict | None:
        """Toda venda precisa de reposicao: tenta um jogador do mercado na mesma
        posicao e overall proximo (ate REPLACEMENT_MAX_OVERALL_GAP abaixo); sem
        opcao ou sem orcamento, usa o melhor agente livre disponivel."""
        position = departed_player.position
        target_overall = max(0.0, float(departed_player.overall or 0) - REPLACEMENT_MAX_OVERALL_GAP)
        seller_roster = await Player.find(Player.team_id == str(seller.id), Player.world_id == world_id).to_list()

        market_candidates = await Player.find(
            Player.world_id == world_id,
            Player.position == position,
            Player.status == PlayerStatus.CONTRATADO,
        ).to_list()
        best = None
        for candidate in market_candidates:
            if not candidate.team_id or candidate.team_id == str(seller.id) or candidate.owner_team_id:
                continue
            if float(candidate.overall or 0) < target_overall:
                continue
            candidate_seller = await get_in_world(Team, candidate.team_id, world_id)
            if not candidate_seller:
                continue
            if await TransferService._is_essential_player(candidate, candidate_seller):
                continue
            asking = round(max(1, int(candidate.market_value or 0)) * NORMAL_ASKING_MULTIPLIER)
            if int(seller.finances.balance or 0) < asking:
                continue
            salary = TransferService._cpu_offer_salary(candidate, seller, strong_need=True)
            passes, _ = TransferService._passes_cpu_interest_filters(candidate, seller, seller_roster, salary)
            if not passes:
                continue
            if best is None or float(candidate.overall or 0) > float(best[0].overall or 0):
                best = (candidate, candidate_seller, asking, salary)

        if best:
            candidate, candidate_seller, asking, salary = best
            candidate_seller.finances.balance += asking
            seller.finances.balance -= asking
            await TransferService._remove_player_from_team(str(candidate.id), candidate_seller)
            await TransferService._add_player_to_team(candidate, seller)
            candidate.team_id = str(seller.id)
            candidate.owner_team_id = None
            candidate.status = PlayerStatus.CONTRATADO
            candidate.salary = salary
            await candidate.replace()
            await candidate_seller.replace()
            await seller.replace()
            now = await _game_date(world_id)
            await Transaction(
                world_id=world_id, team_id=str(seller.id), team_name=seller.name, type="debit",
                category="transfer", description=f"Reposicao: compra de {candidate.name}",
                amount=-asking, date=now, reference_id=str(candidate.id), reference_type="player",
            ).insert()
            await Transaction(
                world_id=world_id, team_id=str(candidate_seller.id), team_name=candidate_seller.name, type="credit",
                category="transfer", description=f"Venda de {candidate.name} (reposicao de {seller.name})",
                amount=asking, date=now, reference_id=str(candidate.id), reference_type="player",
            ).insert()
            return {"player_id": str(candidate.id), "name": candidate.name, "source": "mercado"}

        free_agent = await Player.find(
            Player.world_id == world_id, Player.position == position, Player.status == PlayerStatus.LIVRE,
        ).to_list()
        free_agent = [p for p in free_agent if not p.team_id]
        if not free_agent:
            free_agent = [
                p for p in await Player.find(Player.world_id == world_id, Player.status == PlayerStatus.LIVRE).to_list()
                if not p.team_id
            ]
        if free_agent:
            free_agent.sort(key=lambda p: float(p.overall or 0), reverse=True)
            chosen = free_agent[0]
            salary = TransferService._cpu_offer_salary(chosen, seller, strong_need=True)
            chosen.team_id = str(seller.id)
            chosen.status = PlayerStatus.CONTRATADO
            chosen.salary = salary
            chosen.contract_end = datetime(datetime.utcnow().year + 2, 12, 31)
            await chosen.replace()
            await TransferService._add_player_to_team(chosen, seller)
            await Transaction(
                world_id=world_id, team_id=str(seller.id), team_name=seller.name, type="debit",
                category="free_agent", description=f"Reposicao: contrato com agente livre {chosen.name}",
                amount=0, date=await _game_date(world_id), reference_id=str(chosen.id), reference_type="player",
            ).insert()
            return {"player_id": str(chosen.id), "name": chosen.name, "source": "agente livre"}

        return None

    @staticmethod
    def _player_min_prestige(overall: float) -> int:
        ovr = int(overall)
        if ovr >= 82: return 78
        if ovr >= 77: return 68
        if ovr >= 72: return 58
        if ovr >= 67: return 48
        if ovr >= 62: return 38
        return 25

    @staticmethod
    async def check_destination_acceptance(
        player: Player, seller: Team | None, destination_team: Team,
        offered_salary: int | None = None,
    ) -> tuple[bool, str]:
        """Jogador pode recusar o destino por prestige incompativel, com excecoes
        de idade, contrato perto do fim, moral baixa e pouca minutagem. Jogador
        essencial no clube atual (_is_essential_player) e mais exigente. Teto
        salarial: so recusa se a oferta cair abaixo do salario atual (com
        tolerancia); orcamento do comprador ja e validado em _can_absorb_salary.
        Reaproveitado tanto pelo motor de IA quanto pelas propostas do usuario
        (routes/finance_route.py)."""
        ovr = float(player.overall or 0)
        age = int(player.age or 25)
        moral = float(player.moral or 6.5)
        matches = int(player.monthly_matches or 0)
        current_salary = int(player.salary or 0)
        dest_prestige = int(destination_team.prestige or 50)

        min_prest = TransferService._player_min_prestige(ovr)
        if age > PLAYER_VETERAN_AGE_EXEMPT:
            min_prest = max(0, min_prest - PLAYER_VETERAN_PRESTIGE_RELIEF)

        if player.contract_end:
            now = datetime.utcnow()
            end = player.contract_end.replace(tzinfo=None) if player.contract_end.tzinfo else player.contract_end
            months_left = (end.year - now.year) * 12 + (end.month - now.month)
            if months_left <= PLAYER_CONTRACT_MONTHS_EXEMPT:
                return True, ""

        if seller and await TransferService._is_essential_player(player, seller):
            min_prest += ESSENTIAL_PRESTIGE_MARGIN

        if moral < PLAYER_LOW_MORAL_THRESHOLD:
            min_prest = max(0, min_prest - PLAYER_LOW_MORAL_RELIEF)

        if matches < PLAYER_LOW_MINUTES_MATCHES:
            min_prest = max(0, min_prest - PLAYER_LOW_MINUTES_RELIEF)

        if dest_prestige < min_prest:
            return False, (
                f"{player.name} (OVR {int(ovr)}) exige um clube com prestigio minimo {min_prest}. "
                f"{destination_team.name} tem prestigio {dest_prestige}."
            )

        if offered_salary is not None:
            min_acceptable_salary = round(current_salary * (1 - PLAYER_SALARY_TOLERANCE))
            if offered_salary < min_acceptable_salary:
                return False, (
                    f"{player.name} recusou: salario oferecido (R$ {offered_salary:,}) fica abaixo do atual "
                    f"(R$ {current_salary:,}, tolerancia {int(PLAYER_SALARY_TOLERANCE*100)}%)."
                )

        return True, ""

    @staticmethod
    def _player_rejects_weak_league(player: Player, destination_team: Team) -> bool:
        """Even with both clubs agreed, a strong player can refuse a loan to a club/division he sees as beneath him."""
        overall = float(player.overall or 0)
        division = destination_team.division or 2
        prestige = int(destination_team.prestige or 50)
        if division >= 2 and overall >= 80:
            return True
        if division == 1 and overall >= 78 and prestige < 55:
            return True
        return False

    @staticmethod
    def _contract_ends_this_season(player: Player) -> bool:
        return bool(player.contract_end and player.contract_end.year <= datetime.utcnow().year)

    @staticmethod
    async def apply_user_loan_decision(proposal: TransferProposal, action: str) -> tuple[str, str]:
        """The user (as the selling club) decides on an incoming loan request for their own player."""
        world_id = proposal.world_id
        player = await get_in_world(Player, proposal.player_id, world_id)
        from_team = await get_in_world(Team, proposal.from_team_id, world_id) if proposal.from_team_id else None
        to_team = await get_in_world(Team, proposal.to_team_id, world_id) if proposal.to_team_id else None
        if not player or not from_team or not to_team:
            return "refused", "Dados da proposta nao encontrados."
        if proposal.status != "awaiting_user_decision":
            return proposal.status, "Esta proposta ja foi resolvida."

        if action == "REJECT":
            return "refused", f"Voce recusou o emprestimo de {player.name} para o {to_team.name}."

        if player.status != PlayerStatus.CONTRATADO or player.team_id != str(from_team.id) or player.owner_team_id:
            return "refused", f"{player.name} nao esta mais disponivel para emprestimo."

        if TransferService._player_rejects_weak_league(player, to_team):
            return (
                "refused",
                f"Os clubes se acertaram, mas {player.name} recusou: considera o {to_team.name} fraco demais para seu nivel.",
            )

        await TransferService._remove_player_from_team(str(player.id), from_team)
        await TransferService._add_player_to_team(player, to_team)
        player.owner_team_id = str(from_team.id)
        player.team_id = str(to_team.id)
        player.joined_team_at = await _game_date(world_id)
        player.status = PlayerStatus.EMPRESTADO
        player.loan_end = await _season_end_date(world_id)
        player.listed_for_loan = False
        await player.replace()
        now = await _game_date(world_id)
        await Transaction(
            world_id=world_id, team_id=str(to_team.id), team_name=to_team.name,
            type="debit", category="loan", description=f"Emprestimo de {player.name}",
            amount=0, date=now, reference_id=str(player.id), reference_type="player",
        ).insert()
        await Transaction(
            world_id=world_id, team_id=str(from_team.id), team_name=from_team.name,
            type="credit", category="loan", description=f"Emprestimo de {player.name}",
            amount=0, date=now, reference_id=str(player.id), reference_type="player",
        ).insert()

        siblings = await TransferProposal.find({
            "world_id": world_id,
            "offer_type": "loan",
            "player_id": str(player.id),
            "status": "awaiting_user_decision",
        }).to_list()
        for sibling in siblings:
            if str(sibling.id) == str(proposal.id):
                continue
            sibling.status = "refused"
            sibling.updated_at = datetime.utcnow()
            await sibling.replace()
            await TransferService._close_loan_notifications(sibling, "REJECTED", f"{player.name} foi emprestado para outro clube.")

        return "accepted", f"Voce aceitou o emprestimo. {player.name} foi para o {to_team.name} ate o fim da temporada."

    @staticmethod
    async def _decide_and_apply(proposal: TransferProposal, player: Player, from_team: Team | None, to_team: Team | None):
        if not to_team:
            return "refused", "Clube de destino nao encontrado."
        if player.is_retired:
            return "refused", f"{player.name} aposentou e saiu do mercado."

        offer_details = proposal.offer_details or {}

        # Compra definitiva so fecha dentro da janela do pais do clube
        # comprador - vale pra CPU e pro usuario. Agente livre fica de fora:
        # pode ser contratado em qualquer data (emprestimo ja tinha sua
        # propria checagem de janela mais acima, na geracao/essencialidade).
        if proposal.offer_type == "buy":
            is_europe = (to_team.country or "") in EUROPE_COUNTRIES
            if not TransferService._is_transfer_window_open(await _game_date(proposal.world_id), is_europe):
                return "refused", f"Janela de transferencias fechada para {to_team.name}."

        if proposal.offer_type == "loan":
            if not from_team:
                return "refused", "Jogador sem clube de origem para emprestimo."
            if player.status != PlayerStatus.CONTRATADO or player.team_id != str(from_team.id) or player.owner_team_id:
                return "refused", f"{player.name} nao esta mais disponivel para emprestimo."
            # Para emprestimo, a elegibilidade (prestige, overall vs top-14,
            # folha) ja foi validada na geracao da proposta (ver regras de
            # emprestimo em generate_cpu_market_activity); _passes_cpu_interest_filters
            # e pensado para compra definitiva (exige o contratado ser melhor
            # que o titular, o oposto do que se espera de um emprestimo de
            # desenvolvimento) e por isso nao se aplica aqui.
            if await TransferService._is_essential_player(player, from_team):
                return "refused", f"{from_team.name} recusou o emprestimo. {player.name} e considerado essencial no elenco."

            await TransferService._remove_player_from_team(str(player.id), from_team)
            await TransferService._add_player_to_team(player, to_team)
            player.owner_team_id = str(from_team.id)
            player.team_id = str(to_team.id)
            player.joined_team_at = await _game_date(proposal.world_id)
            player.status = PlayerStatus.EMPRESTADO
            player.loan_end = await _season_end_date(proposal.world_id)
            await player.replace()
            now = await _game_date(proposal.world_id)
            await Transaction(
                world_id=proposal.world_id,
                team_id=str(to_team.id),
                team_name=to_team.name,
                type="debit",
                category="loan",
                description=f"Emprestimo de {player.name}",
                amount=0,
                date=now,
                reference_id=str(player.id),
                reference_type="player",
            ).insert()
            await Transaction(
                world_id=proposal.world_id,
                team_id=str(from_team.id),
                team_name=from_team.name,
                type="credit",
                category="loan",
                description=f"Emprestimo de {player.name}",
                amount=0,
                date=now,
                reference_id=str(player.id),
                reference_type="player",
            ).insert()
            return "accepted", f"{from_team.name} aceitou o emprestimo. {player.name} chegou ao {to_team.name} ate o fim da temporada."

        if proposal.offer_type == "buy":
            if not from_team:
                return "refused", "Jogador sem clube vendedor."

            offered = int(offer_details.get("offered_value") or 0)
            market_value = int(player.market_value or 0)
            if player.listed_for_transfer:
                # Piso de aceite do listado (85% do valor) vale pra CPU e pro
                # usuario igual; abaixo disso nunca aceita.
                min_acceptable = round(market_value * TRANSFER_LISTED_MIN_ACCEPT_RATIO)
                if offered < min_acceptable:
                    return "refused", f"{from_team.name} recusou: oferta abaixo do minimo aceito para jogador a venda ({min_acceptable:,})."
            elif offer_details.get("cpu_initiated"):
                asking_price = int(offer_details.get("asking_price") or market_value)
                if offered < asking_price:
                    return "refused", f"{from_team.name} recusou a compra. Pedia {asking_price:,}, oferta maxima foi {offered:,}."
            else:
                min_acceptable = round(market_value * 0.3) if TransferService._contract_ends_this_season(player) else market_value
                if offered < min_acceptable:
                    return "refused", f"{from_team.name} recusou a compra. Valor minimo esperado: {min_acceptable}."
            if int(to_team.finances.balance or 0) < offered:
                return "refused", f"{to_team.name} nao tem saldo para concluir a compra."
            # Orcamento de transferencia so limita clube europeu (item 4);
            # fora da Europa (Brasil/America do Sul) so o caixa limita, como
            # sempre foi.
            if (to_team.country or "") in EUROPE_COUNTRIES and offered > int(to_team.finances.transfer_budget or 0):
                return "refused", f"{to_team.name} nao tem orcamento de transferencia para esta compra."

            current_season = int(offer_details.get("season") or 0)
            if current_season and await TransferService._recently_acquired(player, proposal.world_id, current_season):
                return "refused", f"{from_team.name} recusou. {player.name} foi contratado nesta temporada e esta protegido."

            seller_roster = await Player.find(Player.team_id == str(from_team.id), Player.world_id == from_team.world_id).to_list()
            remaining = [p for p in seller_roster if str(p.id) != str(player.id)]
            if len(remaining) < MIN_SQUAD_SIZE:
                return "refused", f"{from_team.name} recusou a venda. Elenco ficaria abaixo de {MIN_SQUAD_SIZE} jogadores."
            if TransferService._position_value(player.position) == "GK":
                remaining_gks = sum(1 for p in remaining if TransferService._position_value(p.position) == "GK")
                if remaining_gks < MIN_GOALKEEPERS:
                    return "refused", f"{from_team.name} recusou a venda. Ficaria com menos de {MIN_GOALKEEPERS} goleiros."

            accepts, refusal_reason = await TransferService.check_destination_acceptance(
                player, from_team, to_team, offered_salary=offer_details.get("offered_salary"),
            )
            if not accepts:
                return "refused", refusal_reason

            from_team.finances.balance += offered
            if (from_team.country or "") in EUROPE_COUNTRIES:
                from_team.finances.sales_since_window_reset = int(getattr(from_team.finances, "sales_since_window_reset", 0) or 0) + offered
            to_team.finances.balance -= offered
            to_team.finances.transfer_budget = max(0, int(to_team.finances.transfer_budget or 0) - offered)
            await TransferService._remove_player_from_team(str(player.id), from_team)
            await TransferService._add_player_to_team(player, to_team)
            player.team_id = str(to_team.id)
            player.owner_team_id = None
            player.joined_team_at = await _game_date(proposal.world_id)
            player.status = PlayerStatus.CONTRATADO
            player.listed_for_transfer = False
            player.transfer_listed_manual = False
            player.low_moral_streak = 0
            offered_salary = int(offer_details.get("offered_salary") or 0)
            if offered_salary > int(player.salary or 0):
                player.salary = offered_salary
            years = int(offer_details.get("contract_duration_years") or 0)
            if years > 0:
                player.contract_end = datetime(datetime.utcnow().year + years, 12, 31)
            await player.replace()
            if player.listed_for_loan:
                await TransferService.reevaluate_loan_listings(proposal.world_id, [str(player.id)])
            await from_team.replace()
            await to_team.replace()
            now = await _game_date(proposal.world_id)
            await Transaction(
                world_id=proposal.world_id,
                team_id=str(to_team.id),
                team_name=to_team.name,
                type="debit",
                category="transfer",
                description=f"Compra de {player.name}",
                amount=-offered,
                date=now,
                reference_id=str(player.id),
                reference_type="player",
            ).insert()
            await Transaction(
                world_id=proposal.world_id,
                team_id=str(from_team.id),
                team_name=from_team.name,
                type="credit",
                category="transfer",
                description=f"Venda de {player.name}",
                amount=offered,
                date=now,
                reference_id=str(player.id),
                reference_type="player",
            ).insert()
            replacement = await TransferService._ensure_replacement(from_team, player, proposal.world_id)
            message = f"{from_team.name} aceitou a compra. {player.name} agora e jogador do {to_team.name}."
            if replacement:
                message += f" {from_team.name} repos a posicao com {replacement['name']} ({replacement['source']})."
            return "accepted", message

        if proposal.offer_type == "free_agent":
            if player.status != PlayerStatus.LIVRE or player.team_id is not None:
                return "refused", f"{player.name} nao esta mais disponivel como agente livre."
            salary = int(offer_details.get("offered_salary") or 0)
            years = max(1, min(5, int(offer_details.get("contract_duration_years") or 1)))
            signing_bonus = round(int(player.market_value or 0) * 0.5)
            signing_bonus_months = max(1, years * 12)
            min_salary = max(int(player.salary or 0), int((player.market_value or 0) / 1800), 15000)
            if salary < min_salary:
                return "refused", f"{player.name} recusou a proposta. Salario minimo esperado: {min_salary}."
            if proposal.offer_details.get("cpu_initiated"):
                destination_roster = await Player.find(Player.team_id == str(to_team.id), Player.world_id == to_team.world_id).to_list()
                passes_filters, guard_reason = TransferService._passes_cpu_interest_filters(
                    player,
                    to_team,
                    destination_roster,
                    salary,
                )
                if not passes_filters:
                    return "refused", f"{player.name} recusou/negocio abortado por validacao previa: {guard_reason}."

            player.team_id = str(to_team.id)
            player.owner_team_id = None
            player.joined_team_at = await _game_date(proposal.world_id)
            player.status = PlayerStatus.CONTRATADO
            player.salary = salary
            player.signing_bonus_total = signing_bonus
            player.signing_bonus_monthly = round(signing_bonus / signing_bonus_months)
            player.signing_bonus_months = signing_bonus_months
            player.contract_end = datetime(datetime.utcnow().year + years, 12, 31)
            await player.replace()
            await TransferService._add_player_to_team(player, to_team)
            await Transaction(
                world_id=proposal.world_id,
                team_id=str(to_team.id),
                team_name=to_team.name,
                type="debit",
                category="free_agent",
                description=f"Contrato com agente livre: {player.name} - luvas diluidas",
                amount=-signing_bonus,
                date=await _game_date(proposal.world_id),
                reference_id=str(player.id),
                reference_type="player",
            ).insert()
            return "accepted", f"{player.name} aceitou o contrato e assinou com o {to_team.name}."

        return "refused", "Tipo de proposta invalido."

    @staticmethod
    async def _expire_user_decision_proposals(current_day: int, world_id: str) -> None:
        """Offers for the user's own players time out (max 10 days) without auto-deciding for the user.
        A timeout counts as an implicit no — nothing stops the interested club from trying again later."""
        expired = await TransferProposal.find({
            "status": "awaiting_user_decision",
            "resolves_at_day": {"$lte": current_day},
            "world_id": world_id,
        }).to_list()
        for proposal in expired:
            proposal.status = "expired"
            proposal.updated_at = datetime.utcnow()
            await proposal.replace()
            await Notification.find({
                "type": "transfer_offer",
                "payload.proposal_id": str(proposal.id),
                "world_id": world_id,
            }).update({"$set": {"status": "EXPIRED", "updated_at": datetime.utcnow()}})

    @staticmethod
    async def resolve_pending_proposals(current_day: int, world_id: str = "legacy") -> list[TransferProposal]:
        await TransferService._expire_user_decision_proposals(current_day, world_id)
        proposals = await TransferProposal.find({
            "status": {"$in": ["pending", "awaiting_user_review"]},
            "resolves_at_day": {"$lte": current_day},
            "world_id": world_id,
        }).to_list()

        free_agent_groups: dict[str, list[TransferProposal]] = {}
        for proposal in proposals:
            if proposal.offer_type == "free_agent":
                free_agent_groups.setdefault(str(proposal.player_id), []).append(proposal)
        preferred_offer: dict[str, tuple[str, dict]] = {}
        for player_id, offers in free_agent_groups.items():
            player = await get_in_world(Player, player_id, world_id)
            if not player or player.is_retired:
                continue
            stats = await PlayerStats.find_one(PlayerStats.player_id == player_id, PlayerStats.world_id == world_id)
            ranked = []
            for offer in offers:
                team = await get_in_world(Team, offer.to_team_id, world_id) if offer.to_team_id else None
                if not team:
                    continue
                roster = await Player.find(Player.team_id == str(team.id), Player.world_id == world_id).to_list()
                details = free_agent_offer_score(
                    player,
                    team,
                    int((offer.offer_details or {}).get("offered_salary") or 0),
                    roster,
                    stats,
                )
                ranked.append((details["score"], int((offer.offer_details or {}).get("offered_salary") or 0), int(team.prestige or 0), str(offer.id), details))
            if ranked:
                winner = max(ranked, key=lambda item: (item[0], item[1], item[2]))
                preferred_offer[player_id] = (winner[3], winner[4])

        for proposal in proposals:
            player = await get_in_world(Player, proposal.player_id, world_id)
            from_team = await get_in_world(Team, proposal.from_team_id, world_id) if proposal.from_team_id else None
            to_team = await get_in_world(Team, proposal.to_team_id, world_id) if proposal.to_team_id else None
            player_name = player.name if player else "Jogador"
            origin = from_team.name if from_team else "Agente livre"
            destination = to_team.name if to_team else "Clube interessado"
            if proposal.offer_type == "free_agent" and player and str(player.id) in preferred_offer:
                winner_id, score_details = preferred_offer[str(player.id)]
                proposal.offer_details["player_choice"] = score_details
                if str(proposal.id) != winner_id:
                    result_status, result_message = "refused", f"{player.name} escolheu uma proposta mais atrativa, com nota {score_details['score']:.1f}."
                else:
                    result_status, result_message = await TransferService._decide_and_apply(proposal, player, from_team, to_team)
            else:
                result_status, result_message = (
                    await TransferService._decide_and_apply(proposal, player, from_team, to_team)
                    if player
                    else ("refused", "Jogador nao encontrado.")
                )
            notification_status = "ACCEPTED" if result_status == "accepted" else "REJECTED"
            offer_label = {
                "buy": "compra",
                "loan": "emprestimo",
                "free_agent": "contrato",
            }.get(proposal.offer_type, proposal.offer_type)

            if proposal.to_team_id and not proposal.offer_details.get("cpu_initiated"):
                existing = await Notification.find_one({
                    "type": "transfer_response",
                    "payload.proposal_id": str(proposal.id),
                    "world_id": world_id,
                })
                payload = {
                    "proposal_id": str(proposal.id),
                    "player_id": proposal.player_id,
                    "player_name": player_name,
                    "from_team_id": proposal.from_team_id,
                    "from_team_name": origin,
                    "to_team_id": proposal.to_team_id,
                    "to_team_name": destination,
                    "offer_type": proposal.offer_type,
                    "offer_details": proposal.offer_details,
                    "resolves_at_day": proposal.resolves_at_day,
                    "result": result_status,
                }
                if existing:
                    existing.title = f"Resposta de transferencia: {player_name}"
                    existing.content = result_message
                    existing.status = notification_status
                    existing.payload = payload
                    existing.updated_at = datetime.utcnow()
                    await existing.replace()
                else:
                    notification = Notification(
                        team_id=proposal.to_team_id,
                        title=f"Resposta de transferencia: {player_name}",
                        content=result_message,
                        type="transfer_response",
                        status=notification_status,
                        created_at_round=current_day,
                        expires_at_round=current_day + 5,
                        payload=payload,
                        world_id=world_id,
                    )
                    await notification.insert()

            proposal.status = result_status
            proposal.updated_at = datetime.utcnow()
            await proposal.replace()

        return proposals
