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

# ── Janelas de compra/venda/emprestimo (mes_inicio, dia_inicio, mes_fim,
#    dia_fim) - vale pra CPU e pro usuario. Mesmas janelas que o emprestimo
#    ja usava; agora tambem valem pra compra/venda definitiva.
TRANSFER_WINDOWS_EUROPE = [(7, 1, 8, 31), (1, 1, 1, 31)]
TRANSFER_WINDOWS_DEFAULT = [(4, 1, 4, 30), (9, 1, 9, 15)]  # Brasil/America do Sul

# ── Orcamento de transferencia (clubes europeus, definido a cada janela) ───
TRANSFER_BUDGET_BY_PRESTIGE = [
    (90, 150_000_000),
    (80, 90_000_000),
    (70, 50_000_000),
    (60, 25_000_000),
    (0, 10_000_000),
]
TRANSFER_BUDGET_SALES_SHARE = _float_env("TRANSFER_BUDGET_SALES_SHARE", 0.70)

# ── Lista para venda (listed_for_transfer) dos clubes CPU - reavaliada 1x
#    por mes, nunca para o time do usuario (so ele mexe na propria marca). ──
TRANSFER_LIST_MIN_GAMES_SINCE_ARRIVAL = _int_env("TRANSFER_LIST_MIN_GAMES_SINCE_ARRIVAL", 5)
TRANSFER_LIST_MORAL_VERY_LOW = _float_env("TRANSFER_LIST_MORAL_VERY_LOW", 4.0)   # 1 avaliacao ja basta
TRANSFER_LIST_MORAL_LOW = _float_env("TRANSFER_LIST_MORAL_LOW", 5.5)             # precisa 2 meses seguidos
TRANSFER_LIST_AGE_MIN = _int_env("TRANSFER_LIST_AGE_MIN", 22)
TRANSFER_LIST_USAGE_MAX = _float_env("TRANSFER_LIST_USAGE_MAX", 0.30)
TRANSFER_LIST_POSITION_TOP_N_EXEMPT = _int_env("TRANSFER_LIST_POSITION_TOP_N_EXEMPT", 3)
TRANSFER_LIST_RATING_MIN = _float_env("TRANSFER_LIST_RATING_MIN", 6.0)
TRANSFER_LIST_RATING_MIN_GAMES = _int_env("TRANSFER_LIST_RATING_MIN_GAMES", 5)
TRANSFER_LIST_CONTRACT_MONTHS = _int_env("TRANSFER_LIST_CONTRACT_MONTHS", 6)
TRANSFER_LIST_SQUAD_TOP_N_EXEMPT = _int_env("TRANSFER_LIST_SQUAD_TOP_N_EXEMPT", 14)
TRANSFER_LIST_MAX_PER_CLUB = _int_env("TRANSFER_LIST_MAX_PER_CLUB", 5)
TRANSFER_LIST_LOAN_AGE_LIMIT = _int_env("TRANSFER_LIST_LOAN_AGE_LIMIT", 21)

# ── Preco de quem esta listed_for_transfer - pedido, 1a oferta e piso de
#    aceite, em % do valor de mercado. Vale pra CPU e pro usuario. ──
TRANSFER_LISTED_ASKING_RATIO = _float_env("TRANSFER_LISTED_ASKING_RATIO", 0.95)
TRANSFER_LISTED_FIRST_OFFER_MIN = _float_env("TRANSFER_LISTED_FIRST_OFFER_MIN", 0.80)
TRANSFER_LISTED_FIRST_OFFER_MAX = _float_env("TRANSFER_LISTED_FIRST_OFFER_MAX", 0.90)
TRANSFER_LISTED_MIN_ACCEPT_RATIO = _float_env("TRANSFER_LISTED_MIN_ACCEPT_RATIO", 0.85)

# ── Olheiro: perfis prontos de busca (Mercado > Olheiro). ──
SCOUT_BUILTIN_PRESETS = [
    {
        "key": "artilheiro_jovem",
        "name": "Artilheiro jovem",
        "filters": {"age_max": 23, "position": "ST", "sort_by": "goals", "sort_dir": -1, "per90": True, "min_minutes": 450},
    },
    {
        "key": "volante_marcador",
        "name": "Volante marcador",
        "filters": {"position": "CDM", "sort_by": "tackles_completed", "sort_dir": -1, "per90": True, "min_minutes": 450},
    },
    {
        "key": "armador",
        "name": "Armador",
        "filters": {"position": "CAM", "sort_by": "assists", "sort_dir": -1, "per90": True, "min_minutes": 450},
    },
    {
        "key": "goleiro_seguro",
        "name": "Goleiro seguro",
        "filters": {"position": "GK", "sort_by": "save_percentage", "sort_dir": -1, "min_minutes": 450},
    },
    {
        "key": "bom_e_barato",
        "name": "Bom e barato",
        "filters": {"overall_min": 70, "value_max": 10_000_000, "sort_by": "overall", "sort_dir": -1},
    },
]
