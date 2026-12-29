import random
import logging
from models.player import Player, Position, TacticalRole
from models.coach  import Coach, PlayStyle
from models.team   import Team
from models.match  import MatchEvent, MatchAnalysis, CalculationLog

logger = logging.getLogger(__name__)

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
    TacticalRole.SWEEPER_KEEPER:       ["reflexes", "distribution", "pace"],
    TacticalRole.DISTRIBUTOR:          ["distribution", "passing", "composure"],
    TacticalRole.STOPPER:              ["tackling", "aerial", "physical"],
    TacticalRole.LIBERO:               ["passing", "pace", "positioning"],
    TacticalRole.BALL_PLAYING_CB:      ["passing", "composure", "defending"],
    TacticalRole.ATTACKING_FULLBACK:   ["pace", "dribbling", "passing"],
    TacticalRole.DEFENSIVE_FULLBACK:   ["tackling", "defending", "positioning"],
    TacticalRole.INVERTED_FULLBACK:    ["passing", "dribbling", "composure"],
    TacticalRole.DEFENSIVE:            ["tackling", "defending", "positioning"],
    TacticalRole.BOX_TO_BOX:          ["stamina", "passing", "tackling"],
    TacticalRole.DEEP_LYING_PLAYMAKER: ["passing", "composure", "positioning"],
    TacticalRole.ADVANCED_PLAYMAKER:   ["dribbling", "passing", "composure"],
    TacticalRole.MEZZALA:              ["dribbling", "passing", "shooting"],
    TacticalRole.CARRILERO:            ["stamina", "tackling", "passing"],
    TacticalRole.ATTACKING:            ["shooting", "positioning", "pace"],
    TacticalRole.PRESSING_FORWARD:     ["pace", "stamina", "tackling"],
    TacticalRole.TARGET_MAN:           ["aerial", "physical", "composure"],
    TacticalRole.POACHER:              ["positioning", "shooting", "composure"],
    TacticalRole.FALSE_NINE:           ["dribbling", "passing", "positioning"],
    TacticalRole.WIDE_FORWARD:         ["pace", "dribbling", "shooting"],
}

# Bônus/penalidade da matriz play_style × tactical_role
STYLE_ROLE_MATRIX = {
    PlayStyle.HIGH_PRESS: {
        "bonus":   [TacticalRole.PRESSING_FORWARD, TacticalRole.BOX_TO_BOX, TacticalRole.MEZZALA],
        "penalty": [TacticalRole.STOPPER, TacticalRole.TARGET_MAN, TacticalRole.TRADITIONAL_KEEPER],
    },
    PlayStyle.POSSESSION: {
        "bonus":   [TacticalRole.DEEP_LYING_PLAYMAKER, TacticalRole.ADVANCED_PLAYMAKER, TacticalRole.BALL_PLAYING_CB],
        "penalty": [TacticalRole.STOPPER, TacticalRole.POACHER, TacticalRole.TARGET_MAN],
    },
    PlayStyle.COUNTER_ATTACK: {
        "bonus":   [TacticalRole.WIDE_FORWARD, TacticalRole.ATTACKING, TacticalRole.ATTACKING_FULLBACK],
        "penalty": [TacticalRole.DEEP_LYING_PLAYMAKER, TacticalRole.DEFENSIVE],
    },
    PlayStyle.DIRECT: {
        "bonus":   [TacticalRole.TARGET_MAN, TacticalRole.STOPPER, TacticalRole.LIBERO],
        "penalty": [TacticalRole.ADVANCED_PLAYMAKER, TacticalRole.FALSE_NINE],
    },
    PlayStyle.PARK_THE_BUS: {
        "bonus":   [TacticalRole.STOPPER, TacticalRole.DEFENSIVE, TacticalRole.TRADITIONAL_KEEPER],
        "penalty": [TacticalRole.ATTACKING_FULLBACK, TacticalRole.WIDE_FORWARD],
    },
}

# Pesos de seleção por zona × tactical_role
ZONE_ROLE_WEIGHTS = {
    "attack": {
        TacticalRole.ATTACKING:          3.0,
        TacticalRole.WIDE_FORWARD:       3.0,
        TacticalRole.TARGET_MAN:         3.0,
        TacticalRole.POACHER:            3.0,
        TacticalRole.PRESSING_FORWARD:   2.0,
        TacticalRole.FALSE_NINE:         2.0,
        TacticalRole.ADVANCED_PLAYMAKER: 1.5,
    },
    "midfield": {
        TacticalRole.BOX_TO_BOX:           2.5,
        TacticalRole.DEEP_LYING_PLAYMAKER: 2.0,
        TacticalRole.ADVANCED_PLAYMAKER:   2.0,
        TacticalRole.MEZZALA:              2.0,
        TacticalRole.CARRILERO:            1.5,
        TacticalRole.DEFENSIVE:            1.0,
    },
    "defense": {
        TacticalRole.STOPPER:            1.5,
        TacticalRole.BALL_PLAYING_CB:    1.5,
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
        TacticalRole.BALL_PLAYING_CB:    2.0,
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
    PlayStyle.PARK_THE_BUS:  0.40,
    PlayStyle.HIGH_PRESS:    0.15,
    PlayStyle.COUNTER_ATTACK: 0.10,
    PlayStyle.DIRECT:         0.05,
}

# Multiplicador de acúmulo de pressão por play_style do time DEFENSOR
PRESS_STYLE_MULT = {
    PlayStyle.HIGH_PRESS:     1.4,
    PlayStyle.COUNTER_ATTACK: 0.8,
    PlayStyle.DIRECT:         0.7,
    PlayStyle.POSSESSION:     0.6,
    PlayStyle.PARK_THE_BUS:   0.5,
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
    TacticalRole.BOX_TO_BOX:          2.0,
    TacticalRole.PRESSING_FORWARD:    2.0,
    TacticalRole.WIDE_FORWARD:        1.5,
    TacticalRole.ATTACKING_FULLBACK:  1.5,
    TacticalRole.MEZZALA:             1.3,
    TacticalRole.CARRILERO:           1.3,
    TacticalRole.STOPPER:             0.6,
    TacticalRole.TRADITIONAL_KEEPER:  0.2,
    TacticalRole.SWEEPER_KEEPER:      0.2,
    TacticalRole.DISTRIBUTOR:         0.2,
}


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


def decay_stamina(player_state: dict, player, minute: int):
    """Decai stamina a cada minuto após o minuto 45."""
    if minute < 45:
        return
    pid = str(player.id)
    current = player_state.get(pid, 100.0)
    base_stamina = player.attributes.stamina
    rate_mult = STAMINA_DECAY_RATE.get(player.tactical_role, 1.0)
    decay = (100 - base_stamina) / 10 * rate_mult
    # Goleiros: máximo 0.3 por minuto para evitar desgaste excessivo
    if player.tactical_role in (TacticalRole.TRADITIONAL_KEEPER, TacticalRole.SWEEPER_KEEPER):
        decay = min(decay, 0.3)
    player_state[pid] = max(10.0, current - decay)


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
    Resolve finalização com taxa realista (10-15% de conversão por jogo).
    - 25% erro automático do atacante (chute fora, bloqueado)
    - GK: reflexes×0.5 + handling×0.3 + composure×0.2, ×1.4 (sem cap de 99)
    - threshold máximo: 0.35
    """
    roll = random.random()
    if roll < 0.08:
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
    threshold = max(0.05, min(0.35, 0.50 + gap / 200.0))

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
        aerial_weights = [get_attr(p, "aerial") for p in non_gk_att]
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
    for pid in team.bench_ids:
        p = await get_in_world(Player, pid, team.world_id)
        if p:
            players.append(p)
    return players


async def simulate_match(home_team, away_team, match_instructions: dict | None = None):
    instructions = match_instructions or {}

    home_players = await load_starters(home_team)
    away_players = await load_starters(away_team)
    home_bench   = await load_bench(home_team)
    away_bench   = await load_bench(away_team)

    from services.world_scope import get_in_world
    home_coach = await get_in_world(Coach, home_team.coach_id, home_team.world_id) if home_team.coach_id else None
    away_coach = await get_in_world(Coach, away_team.coach_id, away_team.world_id) if away_team.coach_id else None

    print(f"Home ({home_team.name}): {[p.name for p in home_players]}")
    print(f"Away ({away_team.name}): {[p.name for p in away_players]}")

    subs_used = {"home": 0, "away": 0}

    class NeutralCoach:
        from models.coach import CoachAttributes, Formation
        attributes = CoachAttributes()
        play_style = PlayStyle.POSSESSION
        preferred_formation = "4-3-3"
        man_management = 50

    if not home_coach: home_coach = NeutralCoach()
    if not away_coach: away_coach = NeutralCoach()

    # Verificar se algum dos times é o time do jogador e aplicar estratégia selecionada
    from models.user_team import UserTeam
    user_team = await UserTeam.find_one()
    if user_team:
        if str(home_team.id) == user_team.team_id:
            home_play_style = resolve_play_style(user_team.selected_strategy, home_coach.play_style)
        else:
            home_play_style = home_coach.play_style
        if str(away_team.id) == user_team.team_id:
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

    def add(minute, etype, team, zone=None, player=None, detail=None, calc_log=None):
        nonlocal last_player
        events.append(MatchEvent(
            minute=minute, type=etype, team=team, zone=zone,
            player_name=player.name if player else None,
            detail=detail,
            calculation_log=calc_log,
        ))
        if player and etype in RATING_DELTA:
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
        if player:
            last_player = player.name
            player_event_count[player.name] = player_event_count.get(player.name, 0) + 1

    def pressing_modifier(team, minute):
        diff = score["home"] - score["away"]
        if team == "home" and diff <= -2: return 1.25
        if team == "away" and diff >= 2:  return 1.25
        if team == "home" and diff >= 2:  return 0.85
        if team == "away" and diff <= -2: return 0.85
        return 1.0

    def eff(player, attrs, side):
        sid = str(player.id)
        stp = stamina_state.get(sid, 100.0)
        mor = player.moral
        coach = home_coach if side == "home" else away_coach
        cap = home_captain if side == "home" else away_captain
        instr = instructions.get(sid)
        play_style = home_play_style if side == "home" else away_play_style
        return player_effective_value(player, attrs, stp, mor, coach, instr, cap, play_style)

    add(0, "kickoff", "home", "midfield")
    possession         = "home"
    last_player        = None
    player_event_count = {}

    for minute in range(1, 91):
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

        # Decay de stamina por minuto (a partir do minuto 45, todos os jogadores ativos)
        if minute >= 45:
            for p in home_players + away_players:
                decay_stamina(stamina_state, p, minute)

        # Substituições automáticas por stamina baixa (> minuto 60, máx 3 por time)
        if minute >= 60:
            for side, active_list, bench_list in [
                ("home", home_players, home_bench),
                ("away", away_players, away_bench),
            ]:
                if subs_used[side] >= 5:
                    continue
                for p in active_list:
                    stamina = stamina_state.get(str(p.id), 100.0)
                    logger.debug("[STAMINA] %s: %.1f%%", p.name, stamina)
                tired = [p for p in active_list
                         if stamina_state.get(str(p.id), 100.0) < 30.0
                         and p.position != Position.GK]
                if not tired:
                    continue
                out_p = random.choice(tired)
                if out_p.position == Position.GK:
                    continue
                compat = [p for p in bench_list if p.position == out_p.position]
                if not compat:
                    compat = [p for p in bench_list if p.position != Position.GK]
                if not compat:
                    continue
                in_p = random.choice(compat)
                out_idx = next((i for i, p in enumerate(active_list) if p.id == out_p.id), None)
                if out_idx is None:
                    continue
                active_list[out_idx] = in_p
                bench_list.remove(in_p)
                stamina_state[str(in_p.id)] = 100.0
                player_ratings.setdefault(in_p.name, 6.0)
                subs_used[side] += 1
                add(minute, "substitution", side, "midfield", in_p,
                    detail=f"Saiu: {out_p.name}")

        if random.random() > 0.42:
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
        # pressing é do treinador DEFENSOR — pace+physical dos atacantes representa intensidade do pressing
        def_val = min(avg([eff(m, ["pace", "physical"], def_side) for m in markers]) * (def_coach.attributes.pressing / 100) * press_mod, 99.0)
        success, clog = resolve_duel(att_val, def_val)

        if not success:
            add(minute, "possession_change", possession, zone, passer, calc_log=clog)
            possession = opp
            continue
        add(minute, "pass", possession, zone, passer, calc_log=clog)

        # ── FASE 2: Meio de campo ──
        zone    = "midfield"
        mid     = pick_weighted(get_zone_players(att_players, zone), zone, last_player=last_player, event_count=player_event_count)
        mid_defs = get_zone_players(def_players, zone)

        # Falta — 15% fixo no meio campo (press_mod só amplifica em faltas perigosas)
        if random.random() < 0.15:
            fouler = pick(mid_defs)
            add(minute, "foul", opp, zone, fouler)
            if random.random() < 0.35:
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
                    add(minute, "save", opp, "goal", gk_fk, calc_log=fk_log)
                    if fk_scored:
                        add(minute, "goal", possession, "goal", fk_taker, calc_log=fk_log)
                        score[possession] += 1
                        add(minute, "kickoff", opp, "midfield")
                        possession = opp
            continue

        if mid:
            mid_att = eff(mid, PRIMARY_ATTRS.get(mid.tactical_role, ["passing"]), att_side)
            mid_def = (avg([eff(m, ["tackling", "defending"], def_side) for m in mid_defs]) if mid_defs else 40) * (def_coach.attributes.pressing / 100)
            mid_success, mid_log = resolve_duel(mid_att, mid_def)
        else:
            mid_success, mid_log = True, None

        if not mid_success:
            dribble_chance = 0.60 if mid and mid.tactical_role in (
                TacticalRole.WIDE_FORWARD, TacticalRole.MEZZALA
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
                        add(minute, "tackle", opp, zone, defender, calc_log=drb_log)
                        possession = opp
                        continue
            else:
                add(minute, "possession_change", possession, zone, mid, calc_log=mid_log)
                possession = opp
                continue
        else:
            add(minute, "pass", possession, zone, mid, calc_log=mid_log)

        if mid and mid.tactical_role == TacticalRole.BOX_TO_BOX and random.random() < 0.2:
            add(minute, "tackle", possession, zone, mid)

        # ── Recirculação por play_style ──
        att_play_style = home_play_style if possession == "home" else away_play_style
        recirc_chance = RECIRCULATION_CHANCE.get(att_play_style, 0.20)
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
            if r_ok:
                add(minute, "pass", possession, "midfield", recirc_mid, calc_log=r_log)
            else:
                add(minute, "possession_change", possession, "midfield", recirc_mid, calc_log=r_log)
                possession = opp
                possession_lost = True
                break
        if possession_lost:
            continue

        # ── FASE 3: Ataque ──
        zone    = "attack"
        striker = pick_weighted(get_zone_players(att_players, zone), zone, etype="shot", last_player=last_player, event_count=player_event_count)
        cb_list = get_zone_players(def_players, "defense")

        if random.random() < 0.07:
            add(minute, "offside", possession, zone, striker)
            possession = opp
            continue

        # Falta na área → possível pênalti
        if random.random() < 0.06:
            fouler = pick_weighted(cb_list, "defense", last_player=last_player, event_count=player_event_count)
            add(minute, "foul", opp, zone, fouler)
            if random.random() < 0.15:
                gk_list_pen = get_zone_players(def_players, "goalkeeper")
                gk_pen = pick(gk_list_pen) if gk_list_pen else pick(def_players)
                pen_scored, pen_taker, pen_log = resolve_penalty(att_players, gk_pen)
                add(minute, "penalty", possession, zone, pen_taker, calc_log=pen_log)
                if pen_scored:
                    add(minute, "goal", possession, "goal", pen_taker, calc_log=pen_log)
                    score[possession] += 1
                    add(minute, "kickoff", opp, "midfield")
                    possession = opp
                else:
                    add(minute, "save", opp, "goal", gk_pen, calc_log=pen_log)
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
                add(minute, "tackle", opp, zone, cb, calc_log=cb_log)
                if random.random() < 0.35:
                    add(minute, "corner", possession, "attack")
                    gk_list_cn = get_zone_players(def_players, "goalkeeper")
                    gk_cn = pick(gk_list_cn) if gk_list_cn else pick(def_players)
                    cn_scored, cn_header, cn_log = resolve_corner_goal(
                        att_players, def_players, att_coach, def_coach, gk_cn, stamina_state, minute
                    )
                    add(minute, "save", opp, "goal", gk_cn, calc_log=cn_log)
                    if cn_scored:
                        add(minute, "goal", possession, "goal", cn_header, calc_log=cn_log)
                        score[possession] += 1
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

        # resolve_shot_goal: 25% miss automático + GK×1.4 + threshold máx 0.35
        goal_success, goal_log = resolve_shot_goal(sh_att, gk, att_coach)
        add(minute, "shot", possession, "attack", striker, calc_log=goal_log)

        if goal_success:
            add(minute, "goal", possession, "goal", striker, calc_log=goal_log)
            score[possession] += 1
            add(minute, "kickoff", opp, "midfield")
            possession = opp
        else:
            add(minute, "save", opp, "goal", gk, calc_log=goal_log)
            possession = opp
            if random.random() < 0.40:
                add(minute, "corner", att_side, "attack")
                cn_scored, cn_header, cn_log = resolve_corner_goal(
                    att_players, def_players, att_coach, def_coach, gk, stamina_state, minute
                )
                add(minute, "save", opp, "goal", gk, calc_log=cn_log)
                if cn_scored:
                    add(minute, "goal", att_side, "goal", cn_header, calc_log=cn_log)
                    score[att_side] += 1
                    add(minute, "kickoff", opp, "midfield")
                    possession = opp
                elif random.random() < 0.20:
                    add(minute, "corner", att_side, "attack")

        # Lesões após o minuto 60
        if minute >= 60 and striker:
            sid = str(striker.id)
            stp = stamina_state.get(sid, 100.0)
            injury = injury_roll(striker, stp)
            if injury == "cramp":
                add(minute, "cramp", att_side, zone, striker)
            elif injury:
                add(minute, "injury", att_side, zone, striker, detail=injury)

    # Intervalo
    half_idx = next((i for i, e in enumerate(events) if e.minute >= 45), len(events))
    events.insert(half_idx, MatchEvent(minute=45, type="half_time", team="home", zone="midfield"))

    add(90, "full_time", "home", "midfield")

    return events, score, analysis, player_ratings, stamina_snapshots
