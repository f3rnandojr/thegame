"""Evolucao mensal leve para jogadores de clubes CPU (inclusive emprestados e
base promovida), rodada 1x por virada de mes (nunca por rodada/dia) a partir
de advance_day em game_route.py. O time do usuario ja evolui por rodada em
_auto_train_user_team (routes/training_route.py) - aqui ele so recebe o
declinio de veterano (item 3 do pedido), nunca ganho extra, pra nao contar
crescimento em dobro.
"""
from beanie import BulkWriter

from config import (
    MONTHS_PER_YEAR, CPU_TRAINING_INTENSITY_MULT,
    MONTHLY_DECLINE_AFTER_AGE, MONTHLY_DECLINE_AFTER_AGE_GK, MONTHLY_DECLINE_RATE,
    MONTHLY_GROWTH_NO_MATCH_FACTOR, MONTHLY_GROWTH_MATCH_FULL_USAGE_GAMES,
)
from engine.growth_engine import apply_attribute_growth, points_from_budget, _player_position, yearly_growth_target
from models.player import Player
from models.user_team import UserTeam


def _is_goalkeeper(position: str) -> bool:
    return position.upper() == "GK"


def _decline_threshold(position: str) -> int:
    return MONTHLY_DECLINE_AFTER_AGE_GK if _is_goalkeeper(position) else MONTHLY_DECLINE_AFTER_AGE


def _base_growth_rate(age: int) -> float:
    return yearly_growth_target(age) / MONTHS_PER_YEAR


def _usage_factor(monthly_matches: int) -> float:
    """Quem joga evolui mais que quem nao joga - mesmo emprestado."""
    if monthly_matches <= 0:
        return MONTHLY_GROWTH_NO_MATCH_FACTOR
    return min(1.0, monthly_matches / MONTHLY_GROWTH_MATCH_FULL_USAGE_GAMES)


def _rating_factor(monthly_matches: int, monthly_rating: float) -> float:
    """1.0 com nota ~8 (bom desempenho) pra faixa pedida bater a meta/ano
    exatamente quando o jogador joga e rende bem; nota media (~6.5) ~0.5."""
    if monthly_matches > 0 and monthly_rating > 0:
        return min(1.0, max(0.3, (monthly_rating - 5.0) / 3.0))
    return 0.5


def monthly_growth_budget(age: int, position: str, monthly_matches: int, monthly_rating: float, is_user_player: bool) -> float:
    """Pontos fracionarios de overall a aplicar neste mes (positivo = ganho,
    negativo = declinio). Exposta separada do loop em DB para o projeto
    sem-banco (2 temporadas) poder reusar a mesma formula."""
    budget = 0.0
    threshold = _decline_threshold(position)
    if age > threshold:
        budget += MONTHLY_DECLINE_RATE
    if not is_user_player:
        base = _base_growth_rate(age)
        if base > 0:
            # Clubes CPU treinam na intensidade media entre equilibrado e
            # pesado (item 2) - mesmo multiplicador do treino diario HEAVY
            # em relacao ao BALANCED, so que a media dos dois.
            budget += base * _usage_factor(monthly_matches) * _rating_factor(monthly_matches, monthly_rating) * CPU_TRAINING_INTENSITY_MULT
    return budget


async def process_monthly_growth_cpu_clubs(world_id: str = "legacy") -> dict:
    """Roda 1x por virada de mes. Declinio de veterano vale para todos os
    clubes (inclusive o do usuario); ganho de jovem/base/emprestado so para
    quem NAO esta no time do usuario (que ja evolui por rodada)."""
    user_team = await UserTeam.find_one(UserTeam.world_id == world_id)
    user_team_id = str(user_team.team_id) if user_team else None

    players = await Player.find(Player.world_id == world_id, Player.is_retired != True).to_list()  # noqa: E712

    evolved = 0
    declined = 0
    async with BulkWriter() as bw:
        for player in players:
            is_user_player = user_team_id is not None and str(player.team_id) == user_team_id
            position = _player_position(player)
            age = int(player.age or 0)
            monthly_matches = int(getattr(player, "monthly_matches", 0) or 0)
            monthly_rating = float(getattr(player, "monthly_rating", 0.0) or 0.0)

            budget = monthly_growth_budget(age, position, monthly_matches, monthly_rating, is_user_player)
            points = points_from_budget(budget)
            old_overall = float(player.overall or 0)

            changed = apply_attribute_growth(player, points) if points else False
            if changed:
                new_overall = float(player.overall or 0)
                if new_overall > old_overall:
                    evolved += 1
                elif new_overall < old_overall:
                    declined += 1
                if old_overall > 0:
                    ratio = max(0.5, min(2.0, new_overall / old_overall))
                    player.market_value = max(1, round((player.market_value or 0) * ratio))

            player.monthly_matches = 0
            player.monthly_rating = 0.0
            await player.replace(bulk_writer=bw)

    return {"players_processed": len(players), "evolved": evolved, "declined": declined}
