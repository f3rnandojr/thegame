"""Constantes de configuracao do jogo (valores ajustaveis sem mexer na logica)."""
import os


def _float_env(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


# ── Metas de ganho de overall por ano (jogador que joga e tem potencial,
#    desempenho bom o bastante pra bater o teto dos fatores de uso/nota) ────
# Usadas tanto pelo treino diario do seu time (regime BALANCED) quanto pelo
# motor mensal dos clubes CPU (ver engine/growth_engine.yearly_growth_target).
GROWTH_TARGET_PER_YEAR_U21 = _float_env("GROWTH_TARGET_PER_YEAR_U21", 3.0)
GROWTH_TARGET_PER_YEAR_22_25 = _float_env("GROWTH_TARGET_PER_YEAR_22_25", 1.5)
GROWTH_TARGET_PER_YEAR_26_31 = _float_env("GROWTH_TARGET_PER_YEAR_26_31", 0.25)  # "quase nada"
MONTHS_PER_YEAR = 12
DAILY_TRAINING_ROUNDS_PER_MONTH = _int_env("DAILY_TRAINING_ROUNDS_PER_MONTH", 4)

# Intensidade dos clubes CPU no motor mensal = media entre equilibrado (1.0x)
# e pesado (1.5x) no treino diario.
TRAINING_HEAVY_MULT = _float_env("TRAINING_HEAVY_MULT", 1.5)
TRAINING_LIGHT_MULT = _float_env("TRAINING_LIGHT_MULT", 0.3)
CPU_TRAINING_INTENSITY_MULT = _float_env("CPU_TRAINING_INTENSITY_MULT", (1.0 + TRAINING_HEAVY_MULT) / 2)

# Declinio leve por mes para veteranos, para TODOS os clubes (inclusive o
# time do usuario) - time de campo acima de 31, goleiro acima de 34.
MONTHLY_DECLINE_AFTER_AGE = _int_env("MONTHLY_DECLINE_AFTER_AGE", 31)
MONTHLY_DECLINE_AFTER_AGE_GK = _int_env("MONTHLY_DECLINE_AFTER_AGE_GK", 34)
MONTHLY_DECLINE_RATE = _float_env("MONTHLY_DECLINE_RATE", -0.12)

# Peso do uso (jogos/nota no mes) no ganho de jovens - quem joga evolui mais
# que quem nao joga, mesmo sendo emprestado.
MONTHLY_GROWTH_NO_MATCH_FACTOR = _float_env("MONTHLY_GROWTH_NO_MATCH_FACTOR", 0.3)
MONTHLY_GROWTH_MATCH_FULL_USAGE_GAMES = _int_env("MONTHLY_GROWTH_MATCH_FULL_USAGE_GAMES", 4)
