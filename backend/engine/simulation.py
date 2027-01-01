import random as _random
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from models.player import Player, Position, TacticalRole
from models.coach  import Coach, PlayStyle
from models.team   import Team
from models.match  import MatchEvent, MatchAnalysis, CalculationLog, PlayerPosition
from utils.tactics import detect_formation, sort_players_for_formation
from engine.formation_templates import assign_formation_slots

logger = logging.getLogger(__name__)

MATCHDAY_BENCH_LIMIT = 12

_simulation_rng: ContextVar[object | None] = ContextVar("simulation_rng", default=None)


class _RandomSource:
    def __getattr__(self, name):
        rng = _simulation_rng.get()
        return getattr(rng if rng is not None else _random, name)


random = _RandomSource()


@contextmanager
def seeded_simulation(seed: int):
    token = _simulation_rng.set(_random.Random(seed))
    try:
        yield
    finally:
        _simulation_rng.reset(token)

ZONES = ["goalkeeper", "defense", "midfield", "attack", "goal"]

ZONE_POSITIONS = {
    "goalkeeper": [Position.GK],
    "defense":    [Position.CB, Position.LB, Position.RB],
    "midfield":   [Position.CDM, Position.CM],
    "attack":     [Position.CAM, Position.LW, Position.RW, Position.ST],
}

# Atributos primários por tactical_role — usados para calcular valor efetivo no duelo
PRIMARY_ATTRS = {
    TacticalRole.TRADITIONAL_KEEPER:   ["reflexes", "handling", "composure"],
    TacticalRole.DISTRIBUTOR:          ["distribution", "passing", "composure"],
    TacticalRole.STOPPER:              ["tackling", "aerial", "physical"],
    TacticalRole.LIBERO:               ["passing", "composure", "defending"],
    TacticalRole.DEFENSIVE_FULLBACK:   ["tackling", "defending", "positioning"],
    TacticalRole.ATTACKING_FULLBACK:   ["pace", "dribbling", "passing"],
    TacticalRole.INVERTED_FULLBACK:    ["passing", "dribbling", "composure"],
    TacticalRole.DEFENSIVE:            ["tackling", "defending", "positioning"],
    TacticalRole.BALL_WINNER:          ["tackling", "physical", "stamina"],
    TacticalRole.DEEP_LYING_PLAYMAKER: ["passing", "composure", "positioning"],
    TacticalRole.BOX_TO_BOX:           ["stamina", "passing", "tackling"],
    TacticalRole.RITMISTA:             ["passing", "composure", "dribbling"],
    TacticalRole.ADVANCED_PLAYMAKER:   ["dribbling", "passing", "shooting"],
    TacticalRole.ARMADOR_OFENSIVO:     ["passing", "composure", "positioning"],
    TacticalRole.WIDE_FORWARD:         ["pace", "dribbling", "shooting"],
    TacticalRole.TARGET_MAN:           ["shooting", "positioning", "composure"],
    TacticalRole.FALSE_NINE:           ["dribbling", "passing", "shooting"],
}

# Bônus/penalidade da matriz play_style × tactical_role
STYLE_ROLE_MATRIX = {
    PlayStyle.HIGH_PRESS: {
        "bonus":   [TacticalRole.WIDE_FORWARD, TacticalRole.BOX_TO_BOX, TacticalRole.BALL_WINNER, TacticalRole.DISTRIBUTOR],
        "penalty": [TacticalRole.STOPPER, TacticalRole.TRADITIONAL_KEEPER, TacticalRole.ARMADOR_OFENSIVO],
    },
    PlayStyle.POSSESSION: {
        "bonus":   [TacticalRole.DEEP_LYING_PLAYMAKER, TacticalRole.RITMISTA, TacticalRole.ARMADOR_OFENSIVO, TacticalRole.LIBERO, TacticalRole.DISTRIBUTOR, TacticalRole.FALSE_NINE],
        "penalty": [TacticalRole.STOPPER, TacticalRole.TARGET_MAN, TacticalRole.BALL_WINNER],
    },
    PlayStyle.COUNTER_ATTACK: {
        "bonus":   [TacticalRole.WIDE_FORWARD, TacticalRole.TARGET_MAN, TacticalRole.ATTACKING_FULLBACK, TacticalRole.BOX_TO_BOX, TacticalRole.ADVANCED_PLAYMAKER],
        "penalty": [TacticalRole.DEEP_LYING_PLAYMAKER],
    },
    PlayStyle.DIRECT: {
        "bonus":   [TacticalRole.TARGET_MAN, TacticalRole.STOPPER, TacticalRole.BALL_WINNER],
        "penalty": [TacticalRole.ADVANCED_PLAYMAKER, TacticalRole.FALSE_NINE, TacticalRole.ARMADOR_OFENSIVO, TacticalRole.RITMISTA, TacticalRole.LIBERO],
    },
    PlayStyle.PARK_THE_BUS: {
        "bonus":   [TacticalRole.STOPPER, TacticalRole.DEFENSIVE, TacticalRole.TRADITIONAL_KEEPER, TacticalRole.BALL_WINNER],
        "penalty": [TacticalRole.ATTACKING_FULLBACK, TacticalRole.ADVANCED_PLAYMAKER, TacticalRole.ARMADOR_OFENSIVO],
    },
}

# Pesos de seleção por zona × tactical_role
ZONE_ROLE_WEIGHTS = {
    "attack": {
        TacticalRole.WIDE_FORWARD:       3.0,
        TacticalRole.TARGET_MAN:         3.0,
        TacticalRole.FALSE_NINE:         2.5,
        TacticalRole.ADVANCED_PLAYMAKER: 1.5,
    },
    "midfield": {
        TacticalRole.BOX_TO_BOX:           2.5,
        TacticalRole.ADVANCED_PLAYMAKER:   2.0,
        TacticalRole.RITMISTA:             2.0,
        TacticalRole.DEEP_LYING_PLAYMAKER: 2.0,
        TacticalRole.ARMADOR_OFENSIVO:     1.8,
        TacticalRole.BALL_WINNER:          1.5,
        TacticalRole.DEFENSIVE:            1.0,
    },
    "defense": {
        TacticalRole.STOPPER:            1.5,
        TacticalRole.LIBERO:             1.5,
        TacticalRole.DEFENSIVE_FULLBACK: 1.2,
        TacticalRole.ATTACKING_FULLBACK: 1.2,
        TacticalRole.INVERTED_FULLBACK:  1.5,
    },
}

EVENT_ZONE_WEIGHTS = {
    ("defense", "pass"): {
        TacticalRole.ATTACKING_FULLBACK: 2.0,
        TacticalRole.DEFENSIVE_FULLBACK: 0.8,
        TacticalRole.LIBERO:             2.5,
        TacticalRole.STOPPER:            0.5,
    },
    ("defense", "tackle"): {
        TacticalRole.DEFENSIVE_FULLBACK: 2.5,
        TacticalRole.STOPPER:            2.5,
        TacticalRole.ATTACKING_FULLBACK: 0.8,
    },
    ("attack", "shot"): {
        TacticalRole.ATTACKING_FULLBACK:  1.5,
        TacticalRole.DEFENSIVE_FULLBACK:  0.2,
        TacticalRole.INVERTED_FULLBACK:   1.8,
    },
}

RECIRCULATION_CHANCE = {
    PlayStyle.POSSESSION:     0.60,
    PlayStyle.PARK_THE_BUS:  0.20,
    PlayStyle.HIGH_PRESS:    0.30,
    PlayStyle.COUNTER_ATTACK: 0.10,
    PlayStyle.DIRECT:         0.05,
}

PLAY_CHANCE = {
    PlayStyle.HIGH_PRESS:    0.55,
    PlayStyle.DIRECT:        0.55,
    PlayStyle.PARK_THE_BUS:  0.40,
}

CLEARANCE_CHANCE = {
    PlayStyle.PARK_THE_BUS:   0.55,
    PlayStyle.COUNTER_ATTACK: 0.15,
    PlayStyle.HIGH_PRESS:     0.05,
    PlayStyle.POSSESSION:     0.05,
    PlayStyle.DIRECT:         0.30,
}

# Multiplicador de acúmulo de pressão por play_style do time DEFENSOR
PRESS_STYLE_MULT = {
    PlayStyle.HIGH_PRESS:     1.1,
    PlayStyle.COUNTER_ATTACK: 0.8,
    PlayStyle.DIRECT:         0.7,
    PlayStyle.POSSESSION:     0.6,
    PlayStyle.PARK_THE_BUS:   0.7,
}

RATING_DELTA = {
    "goal":              +1.5,
    "shot":              +0.3,
    "tackle":            +0.4,
    "save":              +0.5,
    "dribble":           +0.3,
    "foul":              -0.2,
    "yellow_card":       -0.5,
    "red_card":          -1.0,
    "possession_change": -0.1,
}

# Taxa de desgaste de stamina por role (multiplicador por minuto)
STAMINA_DECAY_RATE = {
    TacticalRole.BOX_TO_BOX:          1.35,
    TacticalRole.BALL_WINNER:         1.25,
    TacticalRole.WIDE_FORWARD:        1.15,
    TacticalRole.ATTACKING_FULLBACK:  1.15,
    TacticalRole.ADVANCED_PLAYMAKER:  1.10,
    TacticalRole.FALSE_NINE:          1.08,
    TacticalRole.RITMISTA:            1.02,
    TacticalRole.TARGET_MAN:          1.02,
    TacticalRole.ARMADOR_OFENSIVO:    1.0,
    TacticalRole.STOPPER:             0.65,
    TacticalRole.TRADITIONAL_KEEPER:  0.2,
    TacticalRole.DISTRIBUTOR:         0.2,
}

STAMINA_BASE_DIVISOR = 90.0
STAMINA_MIN_BASE_DECAY = 0.18
STAMINA_STYLE_MULTIPLIER = {
    PlayStyle.HIGH_PRESS:     1.25,
    PlayStyle.POSSESSION:     1.00,
    PlayStyle.PARK_THE_BUS:   0.95,
    PlayStyle.COUNTER_ATTACK: 0.80,
    PlayStyle.DIRECT:         0.75,
}

SHOT_AUTO_MISS_CHANCE = 0.08
SHOT_CONVERSION_FACTOR = 0.15
SHOT_REBOUND_CHANCE = 0.90
MAX_SHOT_REBOUNDS = 4
SHOT_QUICK_CHANCE = 0.08
CORNER_CONVERSION_FACTOR = 0.45
DIRECT_FREE_KICK_CONVERSION_FACTOR = 0.60


AERIAL_THREAT_MULT = {
    "elite":  2.0,
    "high":   1.4,
    "normal": 1.0,
    "low":    0.5,
}


def build_opponent_strategy(opp_team, opp_coach, opp_players):
    """Calcula ajustes táticos iniciais do adversário."""
    non_gk = [p for p in opp_players if p.position != Position.GK]
    aerial_player = max(non_gk, key=lambda p: p.attributes.aerial) if non_gk else None
    pressing_mod = {
        PlayStyle.HIGH_PRESS:     1.15,
        PlayStyle.COUNTER_ATTACK: 0.90,
        PlayStyle.PARK_THE_BUS:   0.70,
        PlayStyle.POSSESSION:     1.00,
        PlayStyle.DIRECT:         1.00,
    }.get(opp_coach.play_style, 1.0)
    def_line = {
        PlayStyle.HIGH_PRESS:     "high",
        PlayStyle.PARK_THE_BUS:   "low",
        PlayStyle.COUNTER_ATTACK: "low",
    }.get(opp_coach.play_style, "normal")
    return {
        "aerial_buff_player": aerial_player.name if aerial_player else None,
        "pressing_modifier":  pressing_mod,
        "defensive_line":     def_line,
    }


def adapt_opponent_halftime(score, opp_side, opp_coach, manpower_diff=0):
    user_side = "home" if opp_side == "away" else "away"
    diff = score[opp_side] - score[user_side]
    game_mgmt = getattr(opp_coach, "game_management", "balanced")

    if manpower_diff < 0:
        if game_mgmt == "conservative":
            return PlayStyle.PARK_THE_BUS
        if game_mgmt == "aggressive":
            return PlayStyle.HIGH_PRESS
        return PlayStyle.COUNTER_ATTACK

    if manpower_diff > 0 and game_mgmt == "aggressive":
        return PlayStyle.HIGH_PRESS

    if diff <= -2:
        return PlayStyle.HIGH_PRESS

    if diff == -1:
        return PlayStyle.COUNTER_ATTACK

    if diff >= 2:
        if game_mgmt == "conservative":
            return PlayStyle.PARK_THE_BUS
        elif game_mgmt == "aggressive":
            return opp_coach.play_style
        else:
            return PlayStyle.COUNTER_ATTACK

    if diff == 1:
        if game_mgmt == "conservative":
            return PlayStyle.PARK_THE_BUS
        else:
            return opp_coach.play_style

    return opp_coach.play_style


def avg(values):
    return sum(values) / len(values) if values else 50.0


def get_attr(player, attr_name):
    """Lê atributo do player, suportando distribuição como fallback de passing."""
    val = getattr(player.attributes, attr_name, None)
    if val is None:
        # fallbacks para goleiros sem reflexes/handling/distribution
        fallbacks = {"reflexes": 50, "handling": 50, "distribution": player.attributes.passing}
        val = fallbacks.get(attr_name, 50)
    return val


def role_primary_value(player, role=None):
    """Valor efetivo do jogador baseado nos atributos primários do seu role."""
    r = role or player.tactical_role
    attrs = PRIMARY_ATTRS.get(r, ["passing", "positioning", "composure"])
    return avg([get_attr(player, a) for a in attrs])


def resolve_play_style(strategy_str, fallback):
    """Converte string de estratégia do usuário para PlayStyle enum, com fallback."""
    if not strategy_str:
        return fallback
    _aliases = {
        "total_attack": PlayStyle.HIGH_PRESS,
        "defensive":    PlayStyle.PARK_THE_BUS,
    }
    if strategy_str in _aliases:
        return _aliases[strategy_str]
    try:
        return PlayStyle(strategy_str)
    except ValueError:
        return fallback


def style_role_modifier(coach, player, play_style_override=None):
    """Retorna modificador (1.0 a 1.15 ou 0.85) baseado na matriz play_style × role."""
    play_style = play_style_override if play_style_override is not None else coach.play_style
    matrix = STYLE_ROLE_MATRIX.get(play_style, {})
    role = player.tactical_role
    if role in matrix.get("bonus", []):
        return 1.12
    if role in matrix.get("penalty", []):
        return 0.88
    return 1.0


def moral_modifier(moral: float) -> float:
    if moral > 8.0:
        return 1.10
    if moral >= 6.0:
        return 1.0
    if moral >= 4.0:
        return 0.90
    return 0.80


def instruction_variance(player, instruction: str | None):
    """Aplica variância aleatória baseada na distância entre instruction e tactical_role."""
    if not instruction or instruction == (player.tactical_role.value if player.tactical_role else None):
        return random.uniform(0.90, 1.10)
    # instrução diferente do natural
    natural = player.tactical_role.value if player.tactical_role else ""
    # roles opostos — heurística simples: GK vs ST, stopper vs attacking, etc.
    opposites = {
        "traditional_keeper": ["attacking", "wide_forward", "pressing_forward"],
        "stopper": ["advanced_playmaker", "false_nine", "wide_forward"],
        "attacking": ["stopper", "defensive", "traditional_keeper"],
        "wide_forward": ["stopper", "defensive_fullback"],
    }
    if natural in opposites and instruction in opposites.get(natural, []):
        return random.uniform(0.65, 1.35)
    return random.uniform(0.75, 1.25)


def captain_composure_boost(players, captain_present: bool) -> float:
    return 1.05 if captain_present else 1.0


def effective_stamina_pct(player_state: dict, player) -> float:
    return player_state.get(str(player.id), 100.0)


def stamina_attr_modifier(stamina_pct: float) -> dict:
    """Retorna modificadores por faixa de stamina."""
    if stamina_pct >= 80:
        return {}
    if stamina_pct >= 60:
        return {"pace": 0.90, "shooting": 0.95}
    if stamina_pct >= 40:
        return {"pace": 0.80, "dribbling": 0.85, "composure": 0.90}
    if stamina_pct >= 20:
        return {"_all": 0.75}
    return {"_all": 0.60}


def apply_stamina_modifier(base_val: float, attr_name: str, stamina_pct: float) -> float:
    mods = stamina_attr_modifier(stamina_pct)
    if "_all" in mods:
        return base_val * mods["_all"]
    return base_val * mods.get(attr_name, 1.0)


def player_effective_value(player, attr_names: list, stamina_pct: float,
                            moral: float, coach, instruction: str | None,
                            captain_present: bool, play_style_override=None) -> float:
    raw = avg([get_attr(player, a) for a in attr_names])
    raw = apply_stamina_modifier(raw, attr_names[0] if attr_names else "passing", stamina_pct)
    raw *= moral_modifier(moral)
    raw *= style_role_modifier(coach, player, play_style_override)
    raw *= instruction_variance(player, instruction)
    raw *= captain_composure_boost([], captain_present)
    return min(raw, 99.0)  # teto para evitar distorção no threshold


def attribute_gap_modifier(att_val, def_val):
    gap = att_val - def_val
    base = 0.50
    modifier = gap / 200.0
    return max(0.15, min(0.85, base + modifier))


def make_log(att_val, def_val, roll, success) -> CalculationLog:
    threshold = attribute_gap_modifier(att_val, def_val)
    return CalculationLog(
        att_val=round(att_val, 2),
        def_val=round(def_val, 2),
        threshold=round(threshold, 3),
        roll=round(roll, 3),
        result="success" if success else "failure",
    )


def get_zone_players(players, zone):
    positions = ZONE_POSITIONS.get(zone, [])
    result = [p for p in players if p.position in positions]
    return result or players


def pick(players):
    return random.choice(players) if players else None


def pick_weighted(players, zone, etype=None, last_player=None, event_count=None):
    """Seleciona jogador com peso por tactical_role na zona, ajustado por tipo de evento.
    Reduz peso do último jogador que tocou a bola e de jogadores com muitos eventos."""
    if not players:
        return None
    if len(players) == 1:
        return players[0]
    event_map = EVENT_ZONE_WEIGHTS.get((zone, etype), {}) if etype else {}
    zone_map  = ZONE_ROLE_WEIGHTS.get(zone, {})
    ec = event_count or {}
    weights = []
    for p in players:
        w = event_map.get(p.tactical_role, zone_map.get(p.tactical_role, 1.0))
        if p.name == last_player:
            w *= 0.1
        cnt = ec.get(p.name, 0)
        if cnt >= 8:
            w *= 0.01
        elif cnt >= 5:
            w *= 0.1
        weights.append(w)
    return random.choices(players, weights=weights, k=1)[0]


def decay_stamina(player_state: dict, player, minute: int, play_style=None):
    """Aplica desgaste gradual por minuto, estilo, papel, idade e stamina-base."""
    pid = str(player.id)
    current = player_state.get(pid, 100.0)
    base_stamina = player.attributes.stamina
    rate_mult = STAMINA_DECAY_RATE.get(player.tactical_role, 1.0)
    style_mult = STAMINA_STYLE_MULTIPLIER.get(play_style, 1.0)
    decay = max(STAMINA_MIN_BASE_DECAY, (100 - base_stamina) / STAMINA_BASE_DIVISOR)
    decay *= rate_mult * style_mult
    position = getattr(player.position, "value", str(player.position))
    if position == "GK":
        decay *= 0.08
        decay = min(decay, 0.08)
    elif player.age <= 23:
        decay *= 0.55
    elif player.age <= 25:
        decay *= 0.72
    elif player.age >= 34:
        decay *= 1.22
    elif player.age >= 30:
        decay *= 1.12
    player_state[pid] = max(25.0, current - decay)


def injury_roll(player, stamina_pct: float) -> str | None:
    """Retorna tipo de lesão ou None."""
    base_chance = 0.003
    modifier = 1.0
    if stamina_pct < 20:
        modifier *= 4
    elif stamina_pct < 40:
        modifier *= 2
    if player.injury_proneness > 15:
        modifier *= 2
    elif player.injury_proneness > 10:
        modifier *= 1.5
    if random.random() < base_chance * modifier:
        return random.choices(
            ["muscular", "ankle", "knee", "concussion", "cramp"],
            weights=[40, 25, 5, 10, 20],
        )[0]
    return None


def resolve_shot_goal(sh_att, gk, att_coach):
    """
    Resolve finalização com volume maior e conversão calibrada por tentativa.
    - 8% erro automático do atacante (chute fora, bloqueado)
    - GK: reflexes×0.5 + handling×0.3 + composure×0.2, ×1.4 (sem cap de 99)
    - threshold máximo: 0.35
    """
    roll = random.random()
    if roll < SHOT_AUTO_MISS_CHANCE:
        clog = CalculationLog(att_val=round(sh_att, 2), def_val=0.0,
                              threshold=0.0, roll=round(roll, 3), result="failure")
        return False, clog

    if gk:
        gk_def = (get_attr(gk, "reflexes") * 0.5 +
                  get_attr(gk, "handling") * 0.3 +
                  get_attr(gk, "composure") * 0.2) * 1.4
    else:
        gk_def = 70.0

    sp_boost = att_coach.attributes.set_pieces / 100 * 0.1 + 0.95
    sh_att_mod = sh_att * sp_boost

    gap = sh_att_mod - gk_def
    original_threshold = max(0.05, min(0.35, 0.50 + gap / 200.0))
    threshold = max(
        SHOT_AUTO_MISS_CHANCE,
        SHOT_AUTO_MISS_CHANCE + (original_threshold - SHOT_AUTO_MISS_CHANCE) * SHOT_CONVERSION_FACTOR,
    )

    roll2 = random.random()
    scored = roll2 < threshold
    clog = CalculationLog(att_val=round(sh_att_mod, 2), def_val=round(gk_def, 2),
                          threshold=round(threshold, 3), roll=round(roll2, 3),
                          result="success" if scored else "failure")
    return scored, clog


def resolve_duel(att_val, def_val):
    roll = random.random()
    threshold = attribute_gap_modifier(att_val, def_val)
    success = roll < threshold
    return success, make_log(att_val, def_val, roll, success)


def resolve_corner_goal(att_players, def_players, att_coach, def_coach, gk, stamina_state, minute):
    """Resolve chance de gol em escanteio. Retorna (scored, scorer, calc_log)."""
    non_gk_att = [p for p in att_players if p.position != Position.GK]
    if non_gk_att:
        aerial_weights = [
            get_attr(p, "aerial") * AERIAL_THREAT_MULT.get(
                getattr(p, "aerial_threat", "normal"), 1.0
            )
            for p in non_gk_att
        ]
        header = random.choices(non_gk_att, weights=aerial_weights, k=1)[0]
    else:
        header = pick(att_players)
    defenders = get_zone_players(def_players, "defense")
    def_aerial = avg([get_attr(p, "aerial") for p in defenders]) if defenders else 50.0
    gk_ref = get_attr(gk, "reflexes") if gk else 50.0
    sp = att_coach.attributes.set_pieces
    att_val = min((get_attr(header, "aerial") if header else 50.0) * (1.0 + max(0, sp - 50) / 500), 99.0)
    def_val = min(def_aerial * 0.6 + gk_ref * 0.4, 99.0)
    base_chance = 0.12 + max(0, sp - 50) * 0.001
    threshold = min(base_chance + attribute_gap_modifier(att_val, def_val) * 0.25, 0.35)
    threshold *= CORNER_CONVERSION_FACTOR
    roll = random.random()
    scored = roll < threshold
    clog = CalculationLog(att_val=round(att_val, 2), def_val=round(def_val, 2),
                          threshold=round(threshold, 3), roll=round(roll, 3),
                          result="success" if scored else "failure")
    return scored, header, clog


def resolve_freekick_goal(att_players, def_players, att_coach, gk):
    """Resolve chance de gol em falta direta. Retorna (scored, taker, calc_log)."""
    non_gk = [p for p in att_players if p.position != Position.GK]
    taker = max(non_gk, key=lambda p: get_attr(p, "passing") + get_attr(p, "shooting")) if non_gk else pick(att_players)
    sp = att_coach.attributes.set_pieces
    att_val = min((get_attr(taker, "shooting") * 0.6 + get_attr(taker, "composure") * 0.4) if taker else 50.0, 99.0)
    gk_val = min((get_attr(gk, "reflexes") * 0.6 + get_attr(gk, "composure") * 0.4) if gk else 50.0, 99.0)
    base_chance = 0.08 + max(0, sp - 50) * 0.001
    threshold = min(base_chance + attribute_gap_modifier(att_val, gk_val) * 0.20, 0.25)
    threshold *= DIRECT_FREE_KICK_CONVERSION_FACTOR
    roll = random.random()
    scored = roll < threshold
    clog = CalculationLog(att_val=round(att_val, 2), def_val=round(gk_val, 2),
                          threshold=round(threshold, 3), roll=round(roll, 3),
                          result="success" if scored else "failure")
    return scored, taker, clog


def resolve_penalty(att_players, gk):
    """Resolve pênalti. Retorna (scored, taker, calc_log)."""
    non_gk = [p for p in att_players if p.position != Position.GK]
    taker = max(non_gk, key=lambda p: get_attr(p, "shooting") + get_attr(p, "composure")) if non_gk else pick(att_players)
    att_val = min((get_attr(taker, "shooting") * 0.5 + get_attr(taker, "composure") * 0.5) if taker else 75.0, 99.0)
    # GK tem desvantagem estrutural no pênalti — normalizado para ~75% de conversão
    gk_val = min((get_attr(gk, "reflexes") * 0.6 + get_attr(gk, "composure") * 0.4) if gk else 50.0, 99.0) * 0.65
    roll = random.random()
    threshold = min(max(attribute_gap_modifier(att_val, gk_val) + 0.20, 0.65), 0.85)
    scored = roll < threshold
    clog = CalculationLog(att_val=round(att_val, 2), def_val=round(gk_val, 2),
                          threshold=round(threshold, 3), roll=round(roll, 3),
                          result="success" if scored else "failure")
    return scored, taker, clog


async def load_starters(team):
    from services.world_scope import get_in_world
    players = []
    for pid in team.starter_ids:
        p = await get_in_world(Player, pid, team.world_id)
        if p:
            players.append(p)
    return players


async def load_bench(team):
    from services.world_scope import get_in_world
    players = []
    for pid in team.bench_ids[:MATCHDAY_BENCH_LIMIT]:
        p = await get_in_world(Player, pid, team.world_id)
        if p:
            players.append(p)
    return players


POSITION_ROLE_OPTIONS = {
    Position.GK: {TacticalRole.TRADITIONAL_KEEPER, TacticalRole.SWEEPER_KEEPER, TacticalRole.DISTRIBUTOR},
    Position.CB: {TacticalRole.STOPPER, TacticalRole.LIBERO, TacticalRole.BALL_PLAYING, TacticalRole.NO_NONSENSE},
    Position.LB: {TacticalRole.FULL_BACK, TacticalRole.WING_BACK, TacticalRole.ATTACKING_FULLBACK, TacticalRole.DEFENSIVE_FULLBACK, TacticalRole.INVERTED_FULLBACK},
    Position.RB: {TacticalRole.FULL_BACK, TacticalRole.WING_BACK, TacticalRole.ATTACKING_FULLBACK, TacticalRole.DEFENSIVE_FULLBACK, TacticalRole.INVERTED_FULLBACK},
    Position.CDM: {TacticalRole.ANCHOR, TacticalRole.DEFENSIVE, TacticalRole.BALL_WINNER, TacticalRole.DEEP_LYING_PLAYMAKER},
    Position.CM: {TacticalRole.ANCHOR, TacticalRole.DEFENSIVE, TacticalRole.BALL_WINNER, TacticalRole.DEEP_LYING_PLAYMAKER, TacticalRole.BOX_TO_BOX, TacticalRole.RITMISTA, TacticalRole.ADVANCED_PLAYMAKER},
    Position.CAM: {TacticalRole.ADVANCED_PLAYMAKER, TacticalRole.ARMADOR_OFENSIVO, TacticalRole.SHADOW_STRIKER},
    Position.LW: {TacticalRole.WINGER, TacticalRole.INSIDE_FORWARD, TacticalRole.WIDE_FORWARD},
    Position.RW: {TacticalRole.WINGER, TacticalRole.INSIDE_FORWARD, TacticalRole.WIDE_FORWARD},
    Position.ST: {TacticalRole.ADVANCED_FORWARD, TacticalRole.POACHER, TacticalRole.TARGET_MAN, TacticalRole.FALSE_NINE},
}


def apply_temporary_player_roles(players, role_overrides: dict[str, str]):
    """Return in-memory player copies with selected roles; never persist to Player."""
    if not role_overrides:
        return players

    updated_players = []
    for player in players:
        raw_role = role_overrides.get(str(player.id))
        if not raw_role:
            updated_players.append(player)
            continue
        try:
            selected_role = TacticalRole(raw_role)
        except (TypeError, ValueError):
            updated_players.append(player)
            continue
        if selected_role not in POSITION_ROLE_OPTIONS.get(player.position, set()):
            updated_players.append(player)
            continue
        updated_players.append(player.model_copy(update={"tactical_role": selected_role}))
    return updated_players


def apply_tactical_positions(players, tactical_positions: dict[str, str] | None):
    """Return in-memory player copies whose .position follows the tactical
    slot they were dragged into (Configuracao > Tatica), never persisted to
    Player. Used by the simulation so it keys off the tactical position."""
    if not tactical_positions:
        return players

    updated_players = []
    for player in players:
        raw_position = tactical_positions.get(str(player.id))
        if not raw_position:
            updated_players.append(player)
            continue
        try:
            tactical_position = Position(raw_position)
        except (TypeError, ValueError):
            updated_players.append(player)
            continue
        if tactical_position == player.position:
            updated_players.append(player)
            continue
        updated_players.append(player.model_copy(update={"position": tactical_position}))
    return updated_players


async def simulate_match(home_team, away_team, match_instructions: dict | None = None):
    instructions = match_instructions or {}
    lab_mode = instructions.get("_simulation_lab") is True
    # lab_context (cache de elenco/tecnicos) e independente de lab_mode: usado
    # tambem no avanco de dia normal para evitar releituras, sem ligar o
    # comportamento de IA/adaptacao de lab_mode (que so se aplica a laboratorio
    # de simulacao de verdade, nao a partidas normais de CPU).
    lab_context = instructions.get("_lab_context")
    cached_players = (lab_context or {}).get("players_by_id") or {}
    cached_coaches = (lab_context or {}).get("coaches_by_team_id") or {}
    # Partidas CPU x CPU nao tem replay visual em nenhuma tela (so placar,
    # eventos para estatisticas e o log). Pular o snapshot de posicoes poupa
    # a maior parte do tempo de motor sem mudar evento, estatistica, lesao ou
    # cartao algum.
    skip_positions = instructions.get("_skip_positions_snapshot") is True

    if lab_context:
        def cached_roster(player_ids):
            return [
                cached_players[str(player_id)].model_copy(deep=True)
                for player_id in player_ids
                if str(player_id) in cached_players
            ]

        home_players = cached_roster(home_team.starter_ids)
        away_players = cached_roster(away_team.starter_ids)
        home_bench = cached_roster(home_team.bench_ids[:MATCHDAY_BENCH_LIMIT])
        away_bench = cached_roster(away_team.bench_ids[:MATCHDAY_BENCH_LIMIT])
        home_coach = cached_coaches.get(str(home_team.coach_id)) if home_team.coach_id else None
        away_coach = cached_coaches.get(str(away_team.coach_id)) if away_team.coach_id else None
    else:
        home_players = await load_starters(home_team)
        away_players = await load_starters(away_team)
        home_bench   = await load_bench(home_team)
        away_bench   = await load_bench(away_team)
        from services.world_scope import get_in_world
        home_coach = await get_in_world(Coach, home_team.coach_id, home_team.world_id) if home_team.coach_id else None
        away_coach = await get_in_world(Coach, away_team.coach_id, away_team.world_id) if away_team.coach_id else None

    home_players = apply_tactical_positions(home_players, getattr(home_team, "tactical_positions", None))
    away_players = apply_tactical_positions(away_players, getattr(away_team, "tactical_positions", None))
    home_bench = apply_tactical_positions(home_bench, getattr(home_team, "tactical_positions", None))
    away_bench = apply_tactical_positions(away_bench, getattr(away_team, "tactical_positions", None))

    if not lab_mode:
        print(f"Home ({home_team.name}): {[p.name for p in home_players]}")
        print(f"Away ({away_team.name}): {[p.name for p in away_players]}")

    subs_used = {"home": 0, "away": 0}
    subs_target = {side: random.randint(3, 5) for side in ("home", "away")}
    formation_slots = {
        "home": assign_formation_slots(home_players, getattr(home_team, "current_formation", "4-3-3")),
        "away": assign_formation_slots(away_players, getattr(away_team, "current_formation", "4-3-3")),
    }

    class NeutralCoach:
        from models.coach import CoachAttributes, Formation
        attributes = CoachAttributes()
        play_style = PlayStyle.POSSESSION
        preferred_formation = "4-3-3"
        man_management = 50

    if not home_coach: home_coach = NeutralCoach()
    if not away_coach: away_coach = NeutralCoach()

    # Verificar se algum dos times é o time do jogador e aplicar estratégia selecionada
    if lab_mode:
        user_team = None
    else:
        from models.user_team import UserTeam
        _world_id = getattr(home_team, "world_id", None) or getattr(away_team, "world_id", None)
        user_team = (
            await UserTeam.find_one(UserTeam.world_id == _world_id)
            if _world_id else await UserTeam.find_one()
        )
    player_role_overrides = instructions.get("player_roles") or {}
    if user_team:
        if str(home_team.id) == user_team.team_id:
            home_players = apply_temporary_player_roles(home_players, player_role_overrides)
            home_bench = apply_temporary_player_roles(home_bench, player_role_overrides)
            home_play_style = resolve_play_style(user_team.selected_strategy, home_coach.play_style)
        else:
            home_play_style = home_coach.play_style
        if str(away_team.id) == user_team.team_id:
            away_players = apply_temporary_player_roles(away_players, player_role_overrides)
            away_bench = apply_temporary_player_roles(away_bench, player_role_overrides)
            away_play_style = resolve_play_style(user_team.selected_strategy, away_coach.play_style)
        else:
            away_play_style = away_coach.play_style
    else:
        home_play_style = home_coach.play_style
        away_play_style = away_coach.play_style

    # Stamina state: { player_id_str: float 0-100 }
    stamina_state = {}
    for p in home_players + away_players:
        stamina_state[str(p.id)] = 100.0

    # Capitão presente?
    home_captain = any(p.is_captain for p in home_players)
    away_captain = any(p.is_captain for p in away_players)

    events = []
    score  = {"home": 0, "away": 0}
    player_ratings    = {p.name: 6.0 for p in home_players + away_players}
    analysis          = []
    analyzed_minutes  = set()
    stamina_snapshots = {}
    last_passer      = {"name": None, "team": None}
    passes_completed = {}
    passes_attempted = {}
    player_by_name   = {p.name: p for p in home_players + away_players}
    yellow_cards_in_game = {}
    expelled = set()
    home_recirc_modifier = 1.0
    away_recirc_modifier = 1.0
    home_press_modifier = 1.0
    away_press_modifier = 1.0
    user_team_side = None
    _marking_style = getattr(user_team, "marking_style", "normal") if user_team else "normal"
    if user_team:
        if str(home_team.id) == user_team.team_id:
            user_team_side = "home"
        elif str(away_team.id) == user_team.team_id:
            user_team_side = "away"
    cpu_sides = [side for side in ("home", "away") if side != user_team_side]

    _coach_home_marking = getattr(home_coach, "marking_style", "normal")
    _coach_away_marking = getattr(away_coach, "marking_style", "normal")
    if user_team_side == "home":
        home_marking = _marking_style
        away_marking = _coach_away_marking
    elif user_team_side == "away":
        away_marking = _marking_style
        home_marking = _coach_home_marking
    else:
        home_marking = _coach_home_marking
        away_marking = _coach_away_marking

    # Criar OpponentState para o adversário do user
    from models.opponent_state import OpponentState, OpponentAdjustments
    opp_state  = None
    _opp_info  = None  # (team, coach, players, play_style, side)
    if user_team_side:
        if user_team_side == "home":
            _opp_info = (away_team, away_coach, away_players, away_play_style, "away")
        else:
            _opp_info = (home_team, home_coach, home_players, home_play_style, "home")
        _opp_team, _opp_coach, _opp_players, _opp_style, _opp_side = _opp_info
        _opp_adj = build_opponent_strategy(_opp_team, _opp_coach, _opp_players)
        opp_state = OpponentState(
            team_id=str(_opp_team.id),
            team_name=_opp_team.name,
            original_play_style=_opp_coach.play_style.value,
            current_play_style=_opp_style.value,
            adjustments=OpponentAdjustments(
                aerial_buff_player=_opp_adj["aerial_buff_player"],
                pressing_modifier=_opp_adj["pressing_modifier"],
                defensive_line=_opp_adj["defensive_line"],
            ),
        )
        await opp_state.insert()

    _MARKING_FOUL   = {"normal": 0.72, "aggressive": 0.84, "hard": 0.95}
    _MARKING_YELLOW = {"normal": 0.38, "aggressive": 0.72, "hard": 0.97}
    _MARKING_SECOND_YELLOW_RED = {"normal": 0.022, "aggressive": 0.02, "hard": 0.012}
    _MARKING_TACKLE = {"normal": 0.0,  "aggressive": 0.15, "hard": 0.40}
    event_sequence = 0

    def clamp_pitch(value):
        return round(max(2.0, min(98.0, float(value))), 1)

    def role_value(player):
        role = getattr(player, "tactical_role", None)
        return getattr(role, "value", role) or ""

    def position_value(player):
        position = getattr(player, "position", None)
        return getattr(position, "value", str(position or ""))

    def mirror_bounds(bounds):
        low, high = bounds
        return 100 - high, 100 - low

    def movement_bounds(team, player, attacking=False):
        """Horizontal territory by position/role. Values are home-oriented."""
        position = position_value(player)
        role = role_value(player)

        if position == "GK":
            bounds = (4, 18 if role in ("sweeper_keeper", "distributor") and attacking else 14)
        elif position in ("CB",):
            if role in ("libero", "ball_playing"):
                bounds = (14, 54 if attacking else 44)
            elif role == "stopper":
                bounds = (13, 42 if attacking else 36)
            else:
                bounds = (12, 38 if attacking else 34)
        elif position in ("LB", "RB"):
            if role in ("attacking_fullback", "wing_back"):
                bounds = (16, 72 if attacking else 54)
            elif role == "inverted_fullback":
                bounds = (18, 62 if attacking else 48)
            elif role == "defensive_fullback":
                bounds = (12, 46 if attacking else 38)
            else:
                bounds = (14, 58 if attacking else 44)
        elif position == "CDM":
            if role in ("anchor", "defensive"):
                bounds = (28, 55 if attacking else 48)
            elif role == "deep_lying_playmaker":
                bounds = (25, 62 if attacking else 52)
            elif role == "ball_winner":
                bounds = (24, 66 if attacking else 58)
            else:
                bounds = (28, 60 if attacking else 52)
        elif position == "CM":
            if role == "box_to_box":
                bounds = (24, 78 if attacking else 66)
            elif role in ("ritmista", "deep_lying_playmaker"):
                bounds = (30, 68 if attacking else 60)
            elif role == "ball_winner":
                bounds = (26, 70 if attacking else 62)
            else:
                bounds = (32, 72 if attacking else 62)
        elif position == "CAM":
            if role == "shadow_striker":
                bounds = (46, 90 if attacking else 76)
            else:
                bounds = (42, 84 if attacking else 72)
        elif position in ("LW", "RW"):
            if role in ("inside_forward", "wide_forward"):
                bounds = (48, 94 if attacking else 80)
            elif role == "winger":
                bounds = (44, 92 if attacking else 78)
            else:
                bounds = (46, 88 if attacking else 76)
        elif position == "ST":
            if role == "false_nine":
                bounds = (40, 90 if attacking else 76)
            elif role == "target_man":
                bounds = (52, 94 if attacking else 82)
            else:
                bounds = (50, 96 if attacking else 84)
        else:
            bounds = (20, 80)

        return mirror_bounds(bounds) if team == "away" else bounds

    def clamp_player_x(team, player, x, attacking=False):
        low, high = movement_bounds(team, player, attacking)
        return clamp_pitch(max(low, min(high, float(x))))

    def zone_x(team, zone):
        home_map = {
            "goalkeeper": 8,
            "defense": 24,
            "midfield": 50,
            "attack": 76,
            "goal": 94,
        }
        away_map = {
            "goalkeeper": 92,
            "defense": 76,
            "midfield": 50,
            "attack": 24,
            "goal": 6,
        }
        mapping = home_map if team == "home" else away_map
        return mapping.get(zone or "midfield", 50)

    def player_lane_y(player):
        if not player:
            return 50
        position = getattr(player.position, "value", str(player.position))
        lanes = {
            "GK": 50,
            "LB": 24, "CB": 50, "RB": 76,
            "CDM": 50, "CM": 50, "CAM": 50,
            "LW": 24, "ST": 50, "RW": 76,
        }
        base = lanes.get(position, 50)
        return clamp_pitch(base + random.uniform(-6, 6))

    def pitch_point(team, zone, player=None):
        x = clamp_pitch(zone_x(team, zone) + random.uniform(-5, 5))
        if player:
            x = clamp_player_x(team, player, x, attacking=True)
        return (x, player_lane_y(player))

    def target_point(team, zone, target_zone=None, player=None):
        end_zone = target_zone or {
            "goalkeeper": "defense",
            "defense": "midfield",
            "midfield": "attack",
            "attack": "goal",
            "goal": "midfield",
        }.get(zone or "midfield", zone or "midfield")
        return pitch_point(team, end_zone, player)

    def goalkeeper_save_point(team, player=None):
        x = 8 if team == "home" else 92
        y = 50 + random.uniform(-5.5, 5.5)
        if player:
            x = clamp_player_x(team, player, x, attacking=False)
        return clamp_pitch(x), clamp_pitch(y)

    def formation_anchor(team, player, index, total):
        slot = formation_slots.get(team, {}).get(str(player.id))
        if not slot:
            roster = home_players if team == "home" else away_players
            team_obj = home_team if team == "home" else away_team
            formation_slots[team] = assign_formation_slots(
                roster,
                getattr(team_obj, "current_formation", "4-3-3"),
            )
            slot = formation_slots.get(team, {}).get(str(player.id))
        if slot:
            base_x, base_y = slot
            if team == "away":
                base_x = 100 - base_x
            return base_x, base_y

        position = getattr(player, "position", None)
        fallback_x = {
            "GK": 8, "LB": 24, "CB": 24, "RB": 24,
            "CDM": 40, "CM": 48, "CAM": 58,
            "LW": 72, "ST": 78, "RW": 72,
        }.get(position, 50)
        fallback_y = {
            "GK": 50, "LB": 22, "CB": 50, "RB": 78,
            "CDM": 50, "CM": 50, "CAM": 50,
            "LW": 24, "ST": 50, "RW": 76,
        }.get(position, 50)
        if team == "away":
            fallback_x = 100 - fallback_x
        return fallback_x, fallback_y

    def player_line(player):
        position = getattr(player, "position", None)
        if position == "GK":
            return "goalkeeper"
        if position in ("LB", "CB", "RB"):
            return "defense"
        if position in ("CDM", "CM", "CAM"):
            return "midfield"
        return "attack"

    def phase_shift(side, line, attacking, ball_x):
        direction = 1 if side == "home" else -1
        if attacking:
            advance = {"goalkeeper": 1.0, "defense": 4.0, "midfield": 6.0, "attack": 5.0}
            return direction * advance.get(line, 4.0)

        drop = {"goalkeeper": -0.5, "defense": -3.0, "midfield": -5.0, "attack": -7.0}
        shift = direction * drop.get(line, -4.0)
        own_goal_x = 8 if side == "home" else 92
        if abs(ball_x - own_goal_x) < 34:
            shift += direction * -2.0
        return shift

    def vertical_compactness(base_y, ball_y, line, attacking):
        if line == "goalkeeper":
            return base_y
        pull = {
            "defense": 0.05 if attacking else 0.08,
            "midfield": 0.10 if attacking else 0.12,
            "attack": 0.08 if attacking else 0.10,
        }.get(line, 0.08)
        return base_y + (ball_y - base_y) * pull

    def player_positions_snapshot(event_team, zone, ball_x, ball_y, actor=None):
        positions = []
        active_name = actor.name if actor else None
        for side, roster in [("home", home_players), ("away", away_players)]:
            attacking = side == event_team
            for idx, p in enumerate(roster):
                base_x, base_y = formation_anchor(side, p, idx, len(roster))
                line = player_line(p)
                ball_pull = {
                    "goalkeeper": 0.01,
                    "defense": 0.04 if attacking else 0.03,
                    "midfield": 0.07 if attacking else 0.05,
                    "attack": 0.06 if attacking else 0.04,
                }.get(line, 0.05)
                px = base_x + phase_shift(side, line, attacking, ball_x) + (ball_x - base_x) * ball_pull
                py = vertical_compactness(base_y, ball_y, line, attacking)
                px = clamp_player_x(side, p, px, attacking)
                p_move_low, p_move_high = movement_bounds(side, p, attacking)
                active_player_can_reach_ball = p_move_low <= ball_x <= p_move_high
                if p.name == active_name and active_player_can_reach_ball:
                    px = clamp_player_x(side, p, ball_x, attacking)
                    py = ball_y
                positions.append(PlayerPosition(
                    id=str(p.id),
                    name=p.name,
                    team=side,
                    number=int(getattr(p, "jersey_number", None) or idx + 1),
                    position=str(getattr(p.position, "value", str(p.position))),
                    x=round(float(clamp_pitch(px)), 1),
                    y=round(float(clamp_pitch(py)), 1),
                    has_ball=(p.name == active_name and side == event_team and active_player_can_reach_ball),
                ))
        return positions

    def append_event(minute, etype, team, zone=None, player=None, detail=None,
                     calc_log=None, x=None, y=None, target_x=None, target_y=None,
                     target_player=None, related_player=None):
        nonlocal event_sequence
        if x is None or y is None:
            x, y = pitch_point(team, zone, player)
        player_positions = [] if skip_positions else player_positions_snapshot(team, zone, x, y, player)
        event_sequence += 1
        events.append(MatchEvent(
            minute=minute, type=etype, team=team, zone=zone,
            player_name=player.name if player else None,
            target_player_name=target_player.name if target_player else None,
            related_player_name=related_player.name if related_player else None,
            detail=detail,
            x=x,
            y=y,
            target_x=target_x,
            target_y=target_y,
            event_index=event_sequence,
            player_positions=player_positions,
            calculation_log=calc_log,
        ))

    def add(minute, etype, team, zone=None, player=None, detail=None, calc_log=None,
            target_zone=None, x=None, y=None, target_x=None, target_y=None,
            emit_micro=True, track_player=True, target_player=None, related_player=None):
        nonlocal last_player, event_sequence
        if etype == "save" and player:
            x, y = goalkeeper_save_point(team, player)
            target_x, target_y = x, y
        if x is None or y is None:
            x, y = pitch_point(team, zone, player)
        if target_x is None or target_y is None:
            target_x, target_y = target_point(team, zone, target_zone, player)

        if emit_micro and etype == "pass":
            append_event(minute, "pass_start", team, zone, player, detail, calc_log, x, y, target_x, target_y, target_player=target_player)

        if emit_micro and etype == "shot":
            append_event(minute, "shot_release", team, zone, player, detail, calc_log, x, y, target_x, target_y, related_player=related_player)

        if emit_micro and etype == "tackle":
            append_event(minute, "duel", team, zone, player, detail, calc_log, x, y, target_x, target_y, related_player=related_player)

        events.append(MatchEvent(
            minute=minute, type=etype, team=team, zone=zone,
            player_name=player.name if player else None,
            target_player_name=target_player.name if target_player else None,
            related_player_name=related_player.name if related_player else None,
            detail=detail,
            x=x,
            y=y,
            target_x=target_x,
            target_y=target_y,
            event_index=event_sequence + 1,
            player_positions=[] if skip_positions else player_positions_snapshot(team, zone, x, y, player),
            calculation_log=calc_log,
        ))
        event_sequence += 1

        if emit_micro and etype == "pass":
            append_event(minute, "pass_complete", team, target_zone or zone, target_player or player, detail, calc_log, target_x, target_y, None, None, related_player=passer)

        if emit_micro and etype == "dribble":
            append_event(minute, "carry", team, zone, player, detail, calc_log, x, y, target_x, target_y)

        if emit_micro and etype == "tackle":
            append_event(minute, "tackle_success", team, zone, player, detail, calc_log, x, y, target_x, target_y, related_player=related_player)

        if emit_micro and etype == "foul":
            append_event(minute, "foul_committed", team, zone, player, detail, calc_log, x, y, target_x, target_y)

        if emit_micro and etype in ("corner", "free_kick", "penalty"):
            append_event(minute, "set_piece", team, zone, player, etype, calc_log, x, y, target_x, target_y)

        if emit_micro and etype == "kickoff":
            append_event(minute, "restart", team, zone, player, detail, calc_log, x, y, target_x, target_y)

        if emit_micro and etype == "save":
            append_event(minute, "shot_saved", team, zone, player, detail, calc_log, x, y, target_x, target_y, related_player=related_player)

        if emit_micro and etype == "goal":
            append_event(minute, "ball_in_net", team, "goal", player, detail, calc_log, x, y, target_x, target_y)

        if player and track_player and etype in RATING_DELTA:
            name = player.name
            if name in player_ratings:
                delta = RATING_DELTA[etype]
                if etype == "possession_change" and player:
                    delta = {
                        Position.CB:  -0.05,
                        Position.LB:  -0.05,
                        Position.RB:  -0.05,
                        Position.CDM: -0.08,
                        Position.CM:  -0.12,
                        Position.CAM: -0.12,
                        Position.LW:  -0.15,
                        Position.RW:  -0.15,
                        Position.ST:  -0.15,
                    }.get(player.position, -0.10)
                player_ratings[name] = round(
                    max(1.0, min(10.0, player_ratings[name] + delta)), 2
                )
        if player and track_player:
            last_player = player.name
            player_event_count[player.name] = player_event_count.get(player.name, 0) + 1

    def progression_steps_for_style(play_style):
        if play_style == PlayStyle.POSSESSION:
            return random.choices([1, 2, 3], weights=[25, 50, 25], k=1)[0]
        if play_style == PlayStyle.COUNTER_ATTACK:
            return random.choices([0, 1, 2], weights=[35, 50, 15], k=1)[0]
        if play_style == PlayStyle.DIRECT:
            return random.choices([0, 1], weights=[65, 35], k=1)[0]
        if play_style == PlayStyle.PARK_THE_BUS:
            return random.choices([0, 1], weights=[55, 45], k=1)[0]
        return random.choices([1, 2], weights=[60, 40], k=1)[0]

    def attacking_focus_for_side(team):
        if user_team:
            team_id = str(home_team.id) if team == "home" else str(away_team.id)
            if team_id == user_team.team_id:
                return getattr(user_team, "attacking_focus", "mixed") or "mixed"
        coach = home_coach if team == "home" else away_coach
        focus = getattr(coach, "attacking_focus", "mixed")
        return getattr(focus, "value", str(focus or "mixed"))

    def focus_adjusted_steps(play_style, focus):
        if focus == "direct":
            return random.choices([0, 1], weights=[70, 30], k=1)[0]
        steps = progression_steps_for_style(play_style)
        if focus == "central" and play_style == PlayStyle.POSSESSION:
            return min(3, steps + random.choice([0, 1]))
        return steps

    def player_lane_group(player):
        position = getattr(player.position, "value", str(player.position))
        if position in ("LB", "LW"):
            return "left"
        if position in ("RB", "RW"):
            return "right"
        return "central"

    def focus_player_score(player, focus, zone):
        position = getattr(player.position, "value", str(player.position))
        role = getattr(player, "tactical_role", None)
        role_value = getattr(role, "value", str(role or ""))
        score = 1.0

        if focus == "central":
            if position in ("CDM", "CM", "CAM", "ST"):
                score *= 2.4
            if position in ("LW", "RW", "LB", "RB"):
                score *= 0.55
        elif focus == "wide":
            if position in ("LB", "RB", "LW", "RW"):
                score *= 2.4
            if position in ("CAM", "ST") and zone == "attack":
                score *= 1.15
        elif focus in ("left", "right"):
            lane = player_lane_group(player)
            if lane == focus:
                score *= 3.0
            elif lane == "central":
                score *= 1.2
            else:
                score *= 0.35
        elif focus == "direct":
            if position in ("ST", "LW", "RW", "CAM"):
                score *= 2.2
            if zone == "midfield" and position in ("CDM", "CM"):
                score *= 0.7

        if role_value in ("wide_forward", "winger", "attacking_fullback", "wing_back") and focus in ("wide", "left", "right"):
            score *= 1.25
        if role_value in ("advanced_playmaker", "armador_ofensivo", "ritmista", "false_nine") and focus == "central":
            score *= 1.25
        return score

    def candidate_progression_players(players, zone, current_player=None):
        candidates = get_zone_players(players, zone)
        if current_player and len(candidates) > 1:
            candidates = [p for p in candidates if p.id != current_player.id] or candidates
        return candidates

    def pick_focus_weighted(players, zone, focus, etype=None, current_player=None):
        candidates = candidate_progression_players(players, zone, current_player)
        if not candidates:
            return None
        if len(candidates) == 1:
            return candidates[0]
        event_map = EVENT_ZONE_WEIGHTS.get((zone, etype), {}) if etype else {}
        zone_map = ZONE_ROLE_WEIGHTS.get(zone, {})
        weights = []
        for p in candidates:
            base = event_map.get(p.tactical_role, zone_map.get(p.tactical_role, 1.0))
            if p.name == last_player:
                base *= 0.2
            base *= focus_player_score(p, focus, zone)
            weights.append(max(0.05, base))
        return random.choices(candidates, weights=weights, k=1)[0]

    def emit_visual_carry(minute, team, zone, player, target_zone=None):
        if not player:
            return
        x, y = pitch_point(team, zone, player)
        target_x, target_y = target_point(team, zone, target_zone or zone, player)
        append_event(minute, "carry", team, zone, player, None, None, x, y, target_x, target_y)

    def emit_visual_pass(minute, team, from_zone, to_zone, passer, receiver=None):
        if not passer:
            return
        x, y = pitch_point(team, from_zone, passer)
        target_x, target_y = pitch_point(team, to_zone, receiver or passer)
        append_event(minute, "pass_start", team, from_zone, passer, None, None, x, y, target_x, target_y, target_player=receiver)
        append_event(minute, "pass_complete", team, to_zone, receiver or passer, None, None, target_x, target_y, None, None, related_player=passer)

    def emit_possession_progression(minute, team, from_zone, to_zone, players, play_style, current_player=None):
        focus = attacking_focus_for_side(team)
        steps = focus_adjusted_steps(play_style, focus)
        if steps <= 0:
            return current_player

        carrier = current_player
        current_zone = from_zone

        for step in range(steps):
            is_last_step = step == steps - 1
            if is_last_step:
                end_zone = to_zone
            elif focus == "direct":
                end_zone = to_zone
            elif current_zone == "defense":
                end_zone = "midfield"
            elif current_zone == "midfield":
                end_zone = "midfield"
            else:
                end_zone = to_zone

            receiver = pick_focus_weighted(players, end_zone, focus, etype="pass", current_player=carrier)

            if carrier and random.random() < (0.45 if play_style in (PlayStyle.COUNTER_ATTACK, PlayStyle.HIGH_PRESS) else 0.25):
                emit_visual_carry(minute, team, current_zone, carrier, end_zone)

            if receiver:
                emit_visual_pass(minute, team, current_zone, end_zone, carrier or receiver, receiver)
                carrier = receiver
                current_zone = end_zone

        return carrier or current_player

    def get_possession_modifier(active_players):
        if active_players >= 11:
            return 1.0
        elif active_players == 10:
            return 0.85
        else:
            return 0.70

    def recalculate_player_count_modifiers():
        nonlocal home_recirc_modifier, away_recirc_modifier, home_press_modifier, away_press_modifier
        home_base = get_possession_modifier(len(home_players))
        away_base = get_possession_modifier(len(away_players))
        home_recirc_modifier = home_base + max(0.0, 1.0 - away_base)
        away_recirc_modifier = away_base + max(0.0, 1.0 - home_base)
        home_press_modifier = home_base
        away_press_modifier = away_base

    def pressing_modifier(team, minute):
        diff = score["home"] - score["away"]
        is_second_half = minute >= 45
        is_endgame     = minute >= 75
        count_modifier = home_press_modifier if team == "home" else away_press_modifier

        if team == "home" and diff <= -2: return 1.30 * count_modifier
        if team == "away" and diff >= 2:  return 1.30 * count_modifier

        if is_second_half:
            if team == "home" and diff == -1: return 1.15 * count_modifier
            if team == "away" and diff == 1:  return 1.15 * count_modifier

        if minute >= 70:
            if team == "home" and diff >= 2:  return 0.80 * count_modifier
            if team == "away" and diff <= -2: return 0.80 * count_modifier

        if is_endgame and diff == 0: return 1.20 * count_modifier

        return 1.0 * count_modifier

    def contextual_foul_chance(base_chance, defending_team, minute, cap=0.95):
        chance = base_chance * pressing_modifier(defending_team, minute)
        diff = abs(score["home"] - score["away"])

        if minute >= 75:
            chance *= 1.15
        elif minute >= 60:
            chance *= 1.08

        if minute >= 70 and diff <= 1:
            chance *= 1.12

        total_fouls = sum(1 for event in events if event.type == "foul")
        if minute > 45 and total_fouls < 4:
            chance *= 1.12

        return min(cap, chance)

    def eff(player, attrs, side):
        sid = str(player.id)
        stp = stamina_state.get(sid, 100.0)
        mor = player.moral
        coach = home_coach if side == "home" else away_coach
        cap = home_captain if side == "home" else away_captain
        instr = instructions.get(sid)
        play_style = home_play_style if side == "home" else away_play_style
        return player_effective_value(player, attrs, stp, mor, coach, instr, cap, play_style)

    last_opponent_style_change_minute = None
    last_lab_style_change_minute = {"home": None, "away": None}

    async def reevaluate_opponent_style(minute, reason):
        nonlocal home_play_style, away_play_style, last_opponent_style_change_minute
        if lab_mode:
            changed_any = False
            for side, coach, active_players, opposing_players in (
                ("home", home_coach, home_players, away_players),
                ("away", away_coach, away_players, home_players),
            ):
                last_change = last_lab_style_change_minute[side]
                if last_change is not None and minute - last_change < 10:
                    continue
                manpower_diff = len(active_players) - len(opposing_players)
                new_style = adapt_opponent_halftime(score, side, coach, manpower_diff)
                current_style = home_play_style if side == "home" else away_play_style
                if new_style == current_style:
                    continue

                if side == "home":
                    home_play_style = new_style
                else:
                    away_play_style = new_style
                last_lab_style_change_minute[side] = minute
                changed_any = True
                add(
                    minute,
                    "tactical_adjustment",
                    side,
                    "midfield",
                    detail=f"Estilo: {new_style.value}",
                    emit_micro=False,
                    track_player=False,
                )
            return changed_any

        if not opp_state or not _opp_info:
            return False

        _opp_team, _opp_coach, _opp_players, _opp_style, _opp_side = _opp_info
        user_side = "home" if _opp_side == "away" else "away"
        opp_active = home_players if _opp_side == "home" else away_players
        user_active = home_players if user_side == "home" else away_players
        manpower_diff = len(opp_active) - len(user_active)
        new_style = adapt_opponent_halftime(score, _opp_side, _opp_coach, manpower_diff)
        current_style = home_play_style if _opp_side == "home" else away_play_style
        cooldown_active = (
            last_opponent_style_change_minute is not None
            and minute - last_opponent_style_change_minute < 10
        )
        if new_style == current_style or cooldown_active:
            if reason == "halftime":
                opp_state.changed_at_halftime = False
                opp_state.halftime_score = {"home": score["home"], "away": score["away"]}
                opp_state.updated_at = datetime.utcnow()
                await opp_state.replace()
            return False

        if _opp_side == "home":
            home_play_style = new_style
        else:
            away_play_style = new_style

        opp_state.current_play_style = new_style.value
        if reason == "halftime":
            opp_state.changed_at_halftime = new_style != _opp_coach.play_style
            opp_state.halftime_score = {"home": score["home"], "away": score["away"]}
        opp_state.updated_at = datetime.utcnow()
        await opp_state.replace()
        add(
            minute,
            "tactical_adjustment",
            _opp_side,
            "midfield",
            detail=f"Estilo: {new_style.value}",
            emit_micro=False,
            track_player=False,
        )
        last_opponent_style_change_minute = minute
        return True

    def try_assist(scorer_name, scoring_team, zone_name):
        if (last_passer["name"] and last_passer["team"] == scoring_team
                and last_passer["name"] != scorer_name):
            passer_obj = player_by_name.get(last_passer["name"])
            if passer_obj:
                add(minute, "assist", scoring_team, zone_name, passer_obj)
        last_passer["name"] = None
        last_passer["team"] = None

    add(0, "kickoff", "home", "midfield")
    user_team_id = user_team.team_id if user_team else None
    for side, team, roster in (
        ("home", home_team, home_players + home_bench),
        ("away", away_team, away_players + away_bench),
    ):
        if not user_team_id or str(team.id) != str(user_team_id):
            continue
        for player in roster:
            role = player_role_overrides.get(str(player.id))
            if role and player.tactical_role and player.tactical_role.value == role:
                add(
                    0, "tactical_adjustment", side, "midfield", player,
                    detail=f"Função aplicada: {role}",
                    emit_micro=False, track_player=False,
                )
    possession         = "home"
    last_player        = None
    player_event_count = {}
    halftime_adapted   = False

    for minute in range(1, 91):
        should_adapt_at_halftime = lab_mode or (opp_state and _opp_info)
        if minute == 45 and should_adapt_at_halftime and not halftime_adapted:
            await reevaluate_opponent_style(minute, "halftime")
            halftime_adapted = True

        # Análise de performance nos marcos táticos
        if minute in (45, 60, 75, 90) and minute not in analyzed_minutes:
            analyzed_minutes.add(minute)

            # Snapshot de stamina do marco
            snapshot = {}
            for _side, _active, _bench in [
                ("home", home_players, home_bench),
                ("away", away_players, away_bench),
            ]:
                for _p in _active:
                    snapshot[_p.name] = round(stamina_state.get(str(_p.id), 100.0), 1)
            stamina_snapshots[minute] = snapshot

            # Tabelas de compatibilidade posicional e atributo-chave por posição
            compat_map = {
                Position.CDM: [Position.CM,  Position.CAM],
                Position.CM:  [Position.CDM, Position.CAM],
                Position.CAM: [Position.CM,  Position.LW, Position.RW],
                Position.LW:  [Position.RW,  Position.CAM],
                Position.RW:  [Position.LW,  Position.CAM],
                Position.ST:  [Position.CAM],
                Position.CB:  [Position.CDM],
                Position.LB:  [Position.RB],
                Position.RB:  [Position.LB],
            }
            pos_attr = {
                Position.GK:  "reflexes",
                Position.CB:  "defending",
                Position.LB:  "defending",
                Position.RB:  "defending",
                Position.CDM: "passing",
                Position.CM:  "passing",
                Position.CAM: "dribbling",
                Position.LW:  "dribbling",
                Position.RW:  "dribbling",
                Position.ST:  "shooting",
            }

            for side, active_list, bench_list in [
                ("home", home_players, home_bench),
                ("away", away_players, away_bench),
            ]:
                for p in active_list:
                    rating  = player_ratings.get(p.name, 6.0)
                    stamina = stamina_state.get(str(p.id), 100.0)

                    # Verificar se alguma regra é acionada
                    # Regra 1: rating < 5.5 (independente de stamina)
                    # Regra 2: stamina < 35% (independente de rating)
                    if not (rating < 5.5 or stamina < 35):
                        continue

                    # Urgência: stamina crítica, nota muito baixa, ou combinação
                    urgent = (
                        stamina < 35
                        or rating < 5.0
                        or (rating < 5.5 and stamina < 50)
                    )

                    # Buscar melhor reserva: prioridade 1 mesma posição, 2 compatível, 3 qualquer
                    key_attr   = pos_attr.get(p.position, "passing")
                    same_pos   = [b for b in bench_list if b.position == p.position]
                    compat_pos = compat_map.get(p.position, [])
                    compat     = [b for b in bench_list if b.position in compat_pos]
                    candidates = same_pos or compat or [b for b in bench_list if b.position != Position.GK]
                    best = (
                        max(candidates, key=lambda b: get_attr(b, key_attr))
                        if candidates else None
                    )

                    # Mensagem com dados reais do jogador
                    last_name   = p.name.split()[-1]
                    rating_str  = f"{rating:.1f}"
                    stamina_str = f"{stamina:.0f}%"

                    if stamina < 35:
                        message = f"{last_name} — stamina crítica ({stamina_str}, nota {rating_str})"
                    elif rating < 5.0:
                        message = f"{last_name} — nota {rating_str} (stamina {stamina_str})"
                    else:
                        message = f"{last_name} — nota {rating_str}, stamina {stamina_str}"

                    if best:
                        best_val   = get_attr(best, key_attr)
                        suggestion = f"{best.name.split()[-1]} disponível ({key_attr}: {best_val})"
                    else:
                        suggestion = "Nenhum reserva disponível"

                    analysis.append(MatchAnalysis(
                        minute=minute,
                        type="substitution_suggestion",
                        urgency="urgent" if urgent else None,
                        player_name=p.name,
                        message=message,
                        suggestion=suggestion,
                        suggestion_player=best.name if best else None,
                    ))

            # Alerta de cartão amarelo com marcação agressiva
            if user_team_side and _marking_style in ("aggressive", "hard"):
                alert_list = home_players if user_team_side == "home" else away_players
                for p in alert_list:
                    if yellow_cards_in_game.get(p.name, 0) >= 1:
                        analysis.append(MatchAnalysis(
                            minute=minute,
                            type="performance_alert",
                            urgency="urgent",
                            player_name=p.name,
                            message=f"{p.name.split()[-1]} com cartão amarelo jogando de forma agressiva — risco de expulsão",
                            suggestion="Considere substituir ou reduzir a marcação",
                        ))

        # Desgaste progressivo desde o minuto 1, usando o estilo tático atual de cada time.
        for p in home_players:
            decay_stamina(stamina_state, p, minute, home_play_style)
        for p in away_players:
            decay_stamina(stamina_state, p, minute, away_play_style)

        # Substituições automáticas escalonadas entre 55' e 85'.
        if 55 <= minute <= 85:
            for side, active_list, bench_list in [
                ("home", home_players, home_bench),
                ("away", away_players, away_bench),
            ]:
                if side not in cpu_sides:
                    continue
                target = min(subs_target[side], len(active_list) - 1, len(active_list) - 1 + len(bench_list))
                if subs_used[side] >= target:
                    continue
                due_minute = 55 + round(30 * subs_used[side] / max(target, 1))
                if minute < due_minute:
                    continue
                candidates = [p for p in active_list
                              if p.position != Position.GK and p.name not in expelled]
                if not candidates:
                    continue
                # Prioriza desgaste e nota baixa; o placar também pode antecipar trocas.
                out_p = max(candidates, key=lambda p: (
                    (100 - stamina_state.get(str(p.id), 100.0))
                    + max(0.0, 6.0 - player_ratings.get(p.name, 6.0)) * 5
                    + (8 if score[side] < score["away" if side == "home" else "home"] else 0)
                ))
                compat = [
                    p for p in bench_list
                    if p.position == out_p.position
                    and p.name not in expelled
                ]
                if not compat:
                    compat = [p for p in bench_list if p.position != Position.GK and p.name not in expelled]
                if not compat:
                    continue
                in_p = max(compat, key=lambda p: getattr(p, "overall", 0) or 0)
                out_idx = next((i for i, p in enumerate(active_list) if p.id == out_p.id), None)
                if out_idx is None:
                    continue
                active_list[out_idx] = in_p
                active_list[:] = sort_players_for_formation(active_list)
                bench_list.remove(in_p)
                stamina_state[str(in_p.id)] = 100.0
                player_ratings.setdefault(in_p.name, 6.0)
                subs_used[side] += 1
                new_formation = detect_formation(active_list)
                add(minute, "substitution", side, "midfield", in_p,
                    detail=f"Saiu: {out_p.name}; Formacao: {new_formation}")

        # ── Substituição tática do adversário por placar ──
        if minute in (60, 75, 90):
            tactical_sides = ["away" if user_team_side == "home" else "home"] if user_team_side else ["home", "away"]
            for opp_side in tactical_sides:
                if opp_side not in cpu_sides:
                    continue
                opp_active = away_players if opp_side == "away" else home_players
                opp_bench  = away_bench   if opp_side == "away" else home_bench
                opp_coach  = away_coach   if opp_side == "away" else home_coach
                opp_gm     = getattr(opp_coach, "game_management", "balanced")

                other_side = "away" if opp_side == "home" else "home"
                opp_score  = score[opp_side]
                user_score = score[other_side]
                opp_diff   = opp_score - user_score

                if subs_used[opp_side] >= 5:
                    continue

                # ── Perdendo por 1+ após 60' ──
                if minute >= 60 and opp_diff <= -1:
                    att_roles = {
                        TacticalRole.TARGET_MAN,
                        TacticalRole.WIDE_FORWARD,
                        TacticalRole.FALSE_NINE
                    }
                    atk_in_field = sum(
                        1 for p in opp_active if p.tactical_role in att_roles
                    )

                    if atk_in_field < 2:
                        in_roles = {
                            TacticalRole.ADVANCED_PLAYMAKER,
                            TacticalRole.ARMADOR_OFENSIVO
                        }
                    elif atk_in_field >= 3:
                        in_roles = {TacticalRole.DEEP_LYING_PLAYMAKER}
                    else:
                        in_roles = {
                            TacticalRole.TARGET_MAN,
                            TacticalRole.WIDE_FORWARD,
                            TacticalRole.ADVANCED_PLAYMAKER
                        }

                    out_roles = {
                        TacticalRole.DEFENSIVE,
                        TacticalRole.BALL_WINNER
                    }

                    out_candidates = [
                        p for p in opp_active
                        if p.tactical_role in out_roles
                        and p.name not in expelled
                    ]
                    in_candidates = [
                        p for p in opp_bench
                        if p.tactical_role in in_roles
                        and p.name not in expelled
                    ]

                    if out_candidates and in_candidates:
                        out_p = random.choice(out_candidates)
                        in_p  = random.choice(in_candidates)
                        out_idx = next(
                            (i for i, p in enumerate(opp_active)
                             if p.id == out_p.id), None
                        )
                        if out_idx is not None:
                            opp_active[out_idx] = in_p
                            opp_active[:] = sort_players_for_formation(opp_active)
                            opp_bench.remove(in_p)
                            stamina_state[str(in_p.id)] = 100.0
                            player_ratings.setdefault(in_p.name, 6.0)
                            subs_used[opp_side] += 1
                            new_formation = detect_formation(opp_active)
                            add(minute, "substitution", opp_side, "midfield",
                                in_p, detail=f"Saiu: {out_p.name}; Formacao: {new_formation}")

                # ── Ganhando por 2+ após 75' ──
                elif minute >= 75 and opp_diff >= 2:
                    if opp_gm == "aggressive":
                        pass

                    elif opp_gm == "conservative":
                        out_roles = {
                            TacticalRole.TARGET_MAN,
                            TacticalRole.WIDE_FORWARD,
                            TacticalRole.FALSE_NINE
                        }
                        in_roles = {
                            TacticalRole.DEFENSIVE,
                            TacticalRole.BALL_WINNER,
                            TacticalRole.BOX_TO_BOX
                        }
                        out_candidates = [
                            p for p in opp_active
                            if p.tactical_role in out_roles
                            and p.name not in expelled
                        ]
                        in_candidates = [
                            p for p in opp_bench
                            if p.tactical_role in in_roles
                            and p.name not in expelled
                        ]
                        if out_candidates and in_candidates:
                            out_p = random.choice(out_candidates)
                            in_p  = random.choice(in_candidates)
                            out_idx = next(
                                (i for i, p in enumerate(opp_active)
                                 if p.id == out_p.id), None
                            )
                            if out_idx is not None:
                                opp_active[out_idx] = in_p
                                opp_active[:] = sort_players_for_formation(opp_active)
                                opp_bench.remove(in_p)
                                stamina_state[str(in_p.id)] = 100.0
                                player_ratings.setdefault(in_p.name, 6.0)
                                subs_used[opp_side] += 1
                                new_formation = detect_formation(opp_active)
                                add(minute, "substitution", opp_side, "midfield",
                                    in_p, detail=f"Saiu: {out_p.name}; Formacao: {new_formation}")

                    else:
                        if random.random() < 0.50:
                            out_roles = {
                                TacticalRole.TARGET_MAN,
                                TacticalRole.WIDE_FORWARD,
                                TacticalRole.FALSE_NINE
                            }
                            in_roles = {
                                TacticalRole.DEFENSIVE,
                                TacticalRole.BALL_WINNER,
                                TacticalRole.BOX_TO_BOX
                            }
                            out_candidates = [
                                p for p in opp_active
                                if p.tactical_role in out_roles
                                and p.name not in expelled
                            ]
                            in_candidates = [
                                p for p in opp_bench
                                if p.tactical_role in in_roles
                                and p.name not in expelled
                            ]
                            if out_candidates and in_candidates:
                                out_p = random.choice(out_candidates)
                                in_p  = random.choice(in_candidates)
                                out_idx = next(
                                    (i for i, p in enumerate(opp_active)
                                     if p.id == out_p.id), None
                                )
                                if out_idx is not None:
                                    opp_active[out_idx] = in_p
                                    opp_active[:] = sort_players_for_formation(opp_active)
                                    opp_bench.remove(in_p)
                                    stamina_state[str(in_p.id)] = 100.0
                                    player_ratings.setdefault(in_p.name, 6.0)
                                    subs_used[opp_side] += 1
                                    new_formation = detect_formation(opp_active)
                                    add(minute, "substitution", opp_side,
                                        "midfield", in_p,
                                        detail=f"Saiu: {out_p.name}; Formacao: {new_formation}")

        _gate_style = home_play_style if possession == "home" else away_play_style
        if random.random() > PLAY_CHANCE.get(_gate_style, 0.52):
            if random.random() < SHOT_QUICK_CHANCE:
                quick_att_side = possession
                quick_def_side = "away" if quick_att_side == "home" else "home"
                quick_att_players = home_players if quick_att_side == "home" else away_players
                quick_def_players = away_players if quick_att_side == "home" else home_players
                quick_coach = home_coach if quick_att_side == "home" else away_coach
                quick_attackers = get_zone_players(quick_att_players, "attack")
                quick_shooter = pick_weighted(
                    quick_attackers,
                    "attack",
                    etype="shot",
                    last_player=last_player,
                    event_count=player_event_count,
                )
                quick_goalkeepers = get_zone_players(quick_def_players, "goalkeeper")
                quick_goalkeeper = pick(quick_goalkeepers) if quick_goalkeepers else pick(quick_def_players)
                quick_att_value = eff(
                    quick_shooter,
                    PRIMARY_ATTRS.get(quick_shooter.tactical_role, ["shooting", "composure"]),
                    quick_att_side,
                ) if quick_shooter else 50.0
                quick_goal, quick_log = resolve_shot_goal(quick_att_value, quick_goalkeeper, quick_coach)
                add(minute, "shot", quick_att_side, "attack", quick_shooter, detail="quick_shot", calc_log=quick_log, target_zone="goal")
                if quick_goal:
                    try_assist(quick_shooter.name if quick_shooter else "", quick_att_side, "goal")
                    add(minute, "goal", quick_att_side, "goal", quick_shooter, detail="quick_shot", calc_log=quick_log)
                    score[quick_att_side] += 1
                    await reevaluate_opponent_style(minute, "goal")
                    add(minute, "kickoff", quick_def_side, "midfield")
                    possession = quick_def_side
                else:
                    add(minute, "save", quick_def_side, "goal", quick_goalkeeper, calc_log=quick_log, related_player=quick_shooter)
                    possession = quick_def_side
            continue

        _clear_style = home_play_style if possession == "home" else away_play_style
        _clear_chance = CLEARANCE_CHANCE.get(_clear_style, 0.0)
        if _clear_chance > 0 and random.random() < _clear_chance:
            add(minute, "possession_change", possession, "defense",
                pick(get_zone_players(
                    home_players if possession == "home" else away_players,
                    "defense"
                )))
            possession = "away" if possession == "home" else "home"
            continue

        att_players = home_players if possession == "home" else away_players
        def_players = away_players if possession == "home" else home_players
        att_coach   = home_coach   if possession == "home" else away_coach
        def_coach   = away_coach   if possession == "home" else home_coach
        att_side    = possession
        def_side    = "away" if possession == "home" else "home"

        if not att_players or not def_players:
            continue

        opp = def_side
        press_mod = pressing_modifier(opp, minute)

        # ── FASE 1: Saída pela defesa ──
        zone   = "defense"
        passer = pick_weighted(get_zone_players(att_players, zone), zone, etype="pass", last_player=last_player, event_count=player_event_count)
        if not passer:
            continue
        markers = get_zone_players(def_players, "attack")

        att_val = eff(passer, PRIMARY_ATTRS.get(passer.tactical_role, ["passing"]), att_side)
        passing_floor = get_attr(passer, "passing") * 0.75
        att_val = max(att_val, passing_floor)
        # pressing é do treinador DEFENSOR — pace+physical dos atacantes representa intensidade do pressing
        def_val = min(avg([eff(m, ["pace", "physical"], def_side) for m in markers]) * (def_coach.attributes.pressing / 100) * press_mod, 99.0)
        success, clog = resolve_duel(att_val, def_val)

        if not success:
            passes_attempted[passer.name] = passes_attempted.get(passer.name, 0) + 1
            last_passer["name"] = None
            last_passer["team"] = None
            add(minute, "possession_change", possession, zone, passer, calc_log=clog)
            possession = opp
            continue
        passes_attempted[passer.name] = passes_attempted.get(passer.name, 0) + 1
        passes_completed[passer.name] = passes_completed.get(passer.name, 0) + 1
        last_passer["name"] = passer.name
        last_passer["team"] = possession
        current_carrier = emit_possession_progression(
            minute,
            possession,
            "defense",
            "midfield",
            att_players,
            _gate_style,
            passer,
        )
        if current_carrier:
            last_passer["name"] = current_carrier.name
            last_passer["team"] = possession

        # ── FASE 2: Meio de campo ──
        zone    = "midfield"
        mid     = current_carrier if current_carrier and player_line(current_carrier) == "midfield" else pick_weighted(get_zone_players(att_players, zone), zone, last_player=last_player, event_count=player_event_count)
        mid_defs = get_zone_players(def_players, zone)

        # Falta — chance dinâmica baseada no marking_style do time que defende
        def_marking   = home_marking if def_side == "home" else away_marking
        foul_chance   = contextual_foul_chance(_MARKING_FOUL.get(def_marking, 0.22), opp, minute)
        yellow_chance = _MARKING_YELLOW.get(def_marking, 0.35)
        if random.random() < foul_chance:
            fouler = pick(mid_defs)
            add(minute, "foul", opp, zone, fouler)
            if fouler:
                if yellow_cards_in_game.get(fouler.name, 0) >= 1:
                    if random.random() < _MARKING_SECOND_YELLOW_RED.get(def_marking, 0.02):
                        add(minute, "red_card", opp, zone, fouler, detail="second_yellow")
                        expelled.add(fouler.name)
                        active = away_players if opp == "away" else home_players
                        active[:] = [p for p in active if p.name != fouler.name]
                        recalculate_player_count_modifiers()
                        await reevaluate_opponent_style(minute, "red_card")
                elif random.random() < yellow_chance:
                    yellow_cards_in_game[fouler.name] = yellow_cards_in_game.get(fouler.name, 0) + 1
                    add(minute, "yellow_card", opp, zone, fouler)
            # Falta perigosa → free_kick com chance de gol
            if random.random() < 0.35:
                gk_list_fk = get_zone_players(def_players, "goalkeeper")
                gk_fk = pick(gk_list_fk) if gk_list_fk else pick(def_players)
                add(minute, "free_kick", possession, zone)
                if gk_fk:
                    fk_scored, fk_taker, fk_log = resolve_freekick_goal(
                        att_players, def_players, att_coach, gk_fk
                    )
                    add(minute, "save", opp, "goal", gk_fk, calc_log=fk_log, related_player=fk_taker)
                    if fk_scored:
                        try_assist(fk_taker.name if fk_taker else "", possession, "goal")
                        add(minute, "goal", possession, "goal", fk_taker, calc_log=fk_log)
                        score[possession] += 1
                        await reevaluate_opponent_style(minute, "goal")
                        add(minute, "kickoff", opp, "midfield")
                        possession = opp
            else:
                continue

        # Tackle extra por marking_style agressivo do defensor
        tackle_extra = _MARKING_TACKLE.get(def_marking, 0.0)
        if tackle_extra > 0 and random.random() < tackle_extra:
            tackler = pick(mid_defs)
            if tackler:
                add(minute, "tackle", opp, zone, tackler)
                possession = opp
                if def_marking == "hard" and random.random() < 0.35:
                    add(minute, "foul", opp, zone, tackler)
                    if yellow_cards_in_game.get(tackler.name, 0) >= 1:
                        if random.random() < _MARKING_SECOND_YELLOW_RED.get(def_marking, 0.02):
                            add(minute, "red_card", opp, zone, tackler,
                                detail="second_yellow")
                            expelled.add(tackler.name)
                            active = away_players if opp == "away" else home_players
                            active[:] = [p for p in active if p.name != tackler.name]
                            recalculate_player_count_modifiers()
                            await reevaluate_opponent_style(minute, "red_card")
                    elif random.random() < (0.65 if def_marking == "hard" else 0.30):
                        yellow_cards_in_game[tackler.name] = \
                            yellow_cards_in_game.get(tackler.name, 0) + 1
                        add(minute, "yellow_card", opp, zone, tackler)
                continue

        if mid:
            mid_att = eff(mid, PRIMARY_ATTRS.get(mid.tactical_role, ["passing"]), att_side)
            mid_def = (avg([eff(m, ["tackling", "defending"], def_side) for m in mid_defs]) if mid_defs else 40) * (def_coach.attributes.pressing / 100)
            mid_success, mid_log = resolve_duel(mid_att, mid_def)
        else:
            mid_success, mid_log = True, None

        if not mid_success:
            if mid:
                passes_attempted[mid.name] = passes_attempted.get(mid.name, 0) + 1
                last_passer["name"] = None
                last_passer["team"] = None
            dribble_chance = 0.60 if mid and mid.tactical_role in (
                TacticalRole.WIDE_FORWARD, TacticalRole.ADVANCED_PLAYMAKER,
                TacticalRole.FALSE_NINE, TacticalRole.RITMISTA
            ) else 0.35
            if mid and random.random() < dribble_chance:
                defender = pick(mid_defs)
                if defender:
                    drb_att = eff(mid, ["dribbling"], att_side)
                    drb_def = eff(defender, ["defending", "tackling"], def_side)
                    drb_ok, drb_log = resolve_duel(drb_att, drb_def)
                    if drb_ok:
                        add(minute, "dribble", possession, zone, mid, calc_log=drb_log)
                    else:
                        add(minute, "tackle", opp, zone, defender, calc_log=drb_log, related_player=mid)
                        possession = opp
                        continue
            else:
                add(minute, "possession_change", possession, zone, mid, calc_log=mid_log)
                possession = opp
                continue
        else:
            if mid:
                passes_attempted[mid.name] = passes_attempted.get(mid.name, 0) + 1
                passes_completed[mid.name] = passes_completed.get(mid.name, 0) + 1
                last_passer["name"] = mid.name
                last_passer["team"] = possession
            current_carrier = emit_possession_progression(
                minute,
                possession,
                "midfield",
                "attack",
                att_players,
                _gate_style,
                mid,
            )
            if current_carrier:
                last_passer["name"] = current_carrier.name
                last_passer["team"] = possession

        if mid and mid.tactical_role in (TacticalRole.BOX_TO_BOX, TacticalRole.BALL_WINNER) \
                and random.random() < 0.25:
            add(minute, "tackle", possession, zone, mid)

        # ── Recirculação por play_style ──
        att_play_style = home_play_style if possession == "home" else away_play_style
        recirc_modifier = home_recirc_modifier if possession == "home" else away_recirc_modifier
        recirc_chance = RECIRCULATION_CHANCE.get(att_play_style, 0.20) * recirc_modifier
        possession_lost = False
        for _ in range(2):
            if random.random() >= recirc_chance:
                break
            recirc_mid  = pick_weighted(get_zone_players(att_players, "midfield"), "midfield", last_player=last_player, event_count=player_event_count)
            recirc_defs = get_zone_players(def_players, "midfield")
            if not recirc_mid:
                break
            r_att = eff(recirc_mid, PRIMARY_ATTRS.get(recirc_mid.tactical_role, ["passing"]), att_side)
            r_def = avg([eff(m, ["tackling", "defending"], def_side) for m in recirc_defs]) if recirc_defs else 40
            r_ok, r_log = resolve_duel(r_att, r_def)
            passes_attempted[recirc_mid.name] = passes_attempted.get(recirc_mid.name, 0) + 1
            if r_ok:
                passes_completed[recirc_mid.name] = passes_completed.get(recirc_mid.name, 0) + 1
                last_passer["name"] = recirc_mid.name
                last_passer["team"] = possession
                recirc_receiver = pick_focus_weighted(att_players, "midfield", attacking_focus_for_side(possession), etype="pass", current_player=recirc_mid)
                emit_visual_pass(minute, possession, "midfield", "midfield", recirc_mid, recirc_receiver)
                current_carrier = recirc_receiver or recirc_mid
                last_passer["name"] = current_carrier.name
            else:
                last_passer["name"] = None
                last_passer["team"] = None
                add(minute, "possession_change", possession, "midfield", recirc_mid, calc_log=r_log)
                possession = opp
                possession_lost = True
                break
        if possession_lost:
            continue

        # ── FASE 3: Ataque ──
        zone    = "attack"
        striker = current_carrier if current_carrier and player_line(current_carrier) == "attack" else pick_weighted(get_zone_players(att_players, zone), zone, etype="shot", last_player=last_player, event_count=player_event_count)
        cb_list = get_zone_players(def_players, "defense")

        if random.random() < 0.07:
            add(minute, "offside", possession, zone, striker)
            possession = opp
            continue

        # Falta na área → possível pênalti
        area_foul_chance = contextual_foul_chance(0.065, opp, minute, cap=0.16)
        if random.random() < area_foul_chance:
            fouler = pick_weighted(cb_list, "defense", last_player=last_player, event_count=player_event_count)
            add(minute, "foul", opp, zone, fouler)
            if random.random() < 0.15:
                gk_list_pen = get_zone_players(def_players, "goalkeeper")
                gk_pen = pick(gk_list_pen) if gk_list_pen else pick(def_players)
                pen_scored, pen_taker, pen_log = resolve_penalty(att_players, gk_pen)
                add(minute, "penalty", possession, zone, pen_taker, calc_log=pen_log)
                if pen_scored:
                    last_passer["name"] = None
                    last_passer["team"] = None
                    add(minute, "goal", possession, "goal", pen_taker, calc_log=pen_log)
                    score[possession] += 1
                    await reevaluate_opponent_style(minute, "goal")
                    add(minute, "kickoff", opp, "midfield")
                    possession = opp
                else:
                    add(minute, "save", opp, "goal", gk_pen, calc_log=pen_log, related_player=pen_taker)
                    possession = opp
            else:
                possession = opp
            continue

        cb = pick_weighted(cb_list, "defense", etype="tackle", last_player=last_player, event_count=player_event_count)
        if cb and striker:
            cb_att = eff(cb, PRIMARY_ATTRS.get(cb.tactical_role, ["tackling"]), def_side)
            st_def = eff(striker, ["dribbling", "pace"], att_side)
            cb_wins, cb_log = resolve_duel(cb_att, st_def)

            if cb_wins:
                add(minute, "tackle", opp, zone, cb, calc_log=cb_log, related_player=striker)
                if random.random() < 0.35:
                    add(minute, "corner", possession, "attack")
                    gk_list_cn = get_zone_players(def_players, "goalkeeper")
                    gk_cn = pick(gk_list_cn) if gk_list_cn else pick(def_players)
                    cn_scored, cn_header, cn_log = resolve_corner_goal(
                        att_players, def_players, att_coach, def_coach, gk_cn, stamina_state, minute
                    )
                    add(minute, "save", opp, "goal", gk_cn, calc_log=cn_log, related_player=cn_header)
                    if cn_scored:
                        last_passer["name"] = None
                        last_passer["team"] = None
                        add(minute, "goal", possession, "goal", cn_header, calc_log=cn_log)
                        score[possession] += 1
                        await reevaluate_opponent_style(minute, "goal")
                        add(minute, "kickoff", opp, "midfield")
                        possession = opp
                    elif random.random() < 0.20:
                        add(minute, "corner", possession, "attack")
                possession = opp
                continue

        # ── FASE 4: Finalização ──
        gk_list = get_zone_players(def_players, "goalkeeper")
        gk      = pick(gk_list) if gk_list else pick(def_players)

        if striker:
            sh_att = eff(striker, PRIMARY_ATTRS.get(striker.tactical_role, ["shooting", "composure"]), att_side)
        else:
            sh_att = 50.0

        # 8% miss automático; a conversão final é reduzida pelo fator calibrado.
        goal_success, goal_log = resolve_shot_goal(sh_att, gk, att_coach)
        add(minute, "shot", possession, "attack", striker, calc_log=goal_log, target_zone="goal")

        if goal_success:
            try_assist(striker.name if striker else "", possession, "goal")
            add(minute, "goal", possession, "goal", striker, calc_log=goal_log)
            score[possession] += 1
            await reevaluate_opponent_style(minute, "goal")
            add(minute, "kickoff", opp, "midfield")
            possession = opp
        else:
            add(minute, "save", opp, "goal", gk, calc_log=goal_log, related_player=striker)
            possession = opp
            rebound_scored = False
            for _rebound_index in range(MAX_SHOT_REBOUNDS):
                if random.random() >= SHOT_REBOUND_CHANCE:
                    break
                rebound_candidates = get_zone_players(att_players, "attack")
                rebounder = pick_weighted(
                    rebound_candidates,
                    "attack",
                    etype="shot",
                    last_player=striker.name if striker else last_player,
                    event_count=player_event_count,
                ) or striker
                rebound_att = eff(
                    rebounder,
                    PRIMARY_ATTRS.get(rebounder.tactical_role, ["shooting", "composure"]),
                    att_side,
                ) if rebounder else 50.0
                rebound_success, rebound_log = resolve_shot_goal(rebound_att, gk, att_coach)
                add(minute, "shot", att_side, "attack", rebounder,
                    detail="rebound", calc_log=rebound_log, target_zone="goal")
                if rebound_success:
                    try_assist(rebounder.name if rebounder else "", att_side, "goal")
                    add(minute, "goal", att_side, "goal", rebounder, detail="rebound", calc_log=rebound_log)
                    score[att_side] += 1
                    rebound_scored = True
                    await reevaluate_opponent_style(minute, "goal")
                    add(minute, "kickoff", opp, "midfield")
                    possession = opp
                    break
                else:
                    add(minute, "save", opp, "goal", gk, calc_log=rebound_log, related_player=rebounder)
            
            if not rebound_scored:
                if random.random() < 0.40:
                    add(minute, "corner", att_side, "attack")
                    cn_scored, cn_header, cn_log = resolve_corner_goal(
                        att_players, def_players, att_coach, def_coach, gk, stamina_state, minute
                    )
                    add(minute, "save", opp, "goal", gk, calc_log=cn_log, related_player=cn_header)
                    if cn_scored:
                        last_passer["name"] = None
                        last_passer["team"] = None
                        add(minute, "goal", att_side, "goal", cn_header, calc_log=cn_log)
                        score[att_side] += 1
                        await reevaluate_opponent_style(minute, "goal")
                        add(minute, "kickoff", opp, "midfield")
                        possession = opp

        # Lesões após o minuto 60
        if minute >= 60 and striker:
            sid = str(striker.id)
            stp = stamina_state.get(sid, 100.0)
            injury = injury_roll(striker, stp)
            if injury == "cramp":
                add(minute, "cramp", att_side, zone, striker)
            elif injury:
                add(minute, "injury", att_side, zone, striker, detail=injury)

    # Intervalo — removes qualquer half_time acidental antes de inserir o único oficial
    events = [e for e in events if e.type != "half_time"]
    half_idx = next((i for i, e in enumerate(events) if e.minute >= 45), len(events))
    events.insert(half_idx, MatchEvent(minute=45, type="half_time", team="home", zone="midfield"))

    add(90, "full_time", "home", "midfield")

    all_names = set(passes_attempted) | set(passes_completed)
    pass_stats = {}
    for name in all_names:
        att = passes_attempted.get(name, 0)
        comp = passes_completed.get(name, 0)
        pass_stats[name] = {
            "attempted":  att,
            "completed":  comp,
            "accuracy":   round(comp / att * 100, 1) if att > 0 else 0.0,
        }

    return events, score, analysis, player_ratings, stamina_snapshots, pass_stats, opp_state
