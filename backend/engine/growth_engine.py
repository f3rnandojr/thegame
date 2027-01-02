import random

from models.player import Player


def calc_market_value(overall: float, age: int, potential: int = 0) -> int:
    ovr = int(overall)
    if ovr >= 80:   base = 6_000_000
    elif ovr >= 75: base = 3_500_000
    elif ovr >= 70: base = 2_000_000
    elif ovr >= 65: base = 1_000_000
    elif ovr >= 60: base = 500_000
    else:           base = 200_000

    if age <= 19:   age_mult = 1.8
    elif age <= 21: age_mult = 1.5
    elif age <= 23: age_mult = 1.3
    elif age <= 26: age_mult = 1.1
    elif age <= 29: age_mult = 1.0
    elif age <= 32: age_mult = 0.7
    else:           age_mult = 0.4

    pot_bonus = 1.0
    if potential >= 82 and age <= 22:   pot_bonus = 1.3
    elif potential >= 78 and age <= 24: pot_bonus = 1.15

    return round(base * age_mult * pot_bonus)


# ── Overall rating (derived from individual attributes, same formula used at
#    player creation in routes/teams.py) ─────────────────────────────────────

def calc_overall(position: str, attrs: dict) -> int:
    p = position.upper()
    g = lambda k: attrs.get(k, 50) or 50
    base_keys = [
        "pace", "passing", "dribbling", "shooting", "defending", "tackling",
        "aerial", "physical", "stamina", "composure", "positioning",
    ]
    if p == "GK":
        base_keys += ["reflexes", "handling", "distribution"]
    general = sum(g(k) for k in base_keys) / len(base_keys)
    blend = lambda role_score: round(role_score * 0.8 + general * 0.2)
    if p == "GK":
        if not attrs.get("reflexes") or not attrs.get("handling"):
            return 0
        return blend(g("reflexes")*0.3 + g("handling")*0.3 + g("composure")*0.2 + g("distribution")*0.2)
    if p == "CB":   return blend(g("defending")*0.3 + g("tackling")*0.3 + g("aerial")*0.2 + g("physical")*0.2)
    if p in ("LB","RB"): return blend(g("tackling")*0.25 + g("pace")*0.25 + g("defending")*0.25 + g("passing")*0.25)
    if p == "CDM":  return blend(g("tackling")*0.3 + g("defending")*0.3 + g("passing")*0.2 + g("stamina")*0.2)
    if p == "CM":   return blend(g("passing")*0.3 + g("stamina")*0.25 + g("tackling")*0.2 + g("composure")*0.25)
    if p == "CAM":  return blend(g("passing")*0.3 + g("dribbling")*0.3 + g("shooting")*0.2 + g("composure")*0.2)
    if p in ("LW","RW"): return blend(g("pace")*0.3 + g("dribbling")*0.3 + g("shooting")*0.2 + g("passing")*0.2)
    if p == "ST":   return blend(g("shooting")*0.35 + g("positioning")*0.3 + g("pace")*0.2 + g("composure")*0.15)
    return 0


# Attributes that move the needle the most for each position - growth (and
# age-related decline) is distributed only across these so a center-back
# doesn't randomly get better at shooting, etc.
POSITION_GROWABLE_ATTRS = {
    "GK":  ["reflexes", "handling", "distribution", "composure", "positioning"],
    "CB":  ["defending", "tackling", "aerial", "physical", "positioning"],
    "LB":  ["tackling", "pace", "defending", "passing", "stamina"],
    "RB":  ["tackling", "pace", "defending", "passing", "stamina"],
    "CDM": ["tackling", "defending", "passing", "stamina", "positioning"],
    "CM":  ["passing", "stamina", "tackling", "composure", "dribbling"],
    "CAM": ["passing", "dribbling", "shooting", "composure", "positioning"],
    "LW":  ["pace", "dribbling", "shooting", "passing", "composure"],
    "RW":  ["pace", "dribbling", "shooting", "passing", "composure"],
    "ST":  ["shooting", "positioning", "pace", "composure", "dribbling"],
}


def _player_position(player) -> str:
    pos = getattr(player, "position", "")
    return str(pos.value if hasattr(pos, "value") else pos).upper()


def points_from_budget(budget: float) -> int:
    """Turns a fractional growth budget (e.g. 0.04 overall-points/round, as
    produced by the old scalar-overall system) into a whole number of
    attribute points, using the fractional part as a probability so the
    long-run average growth rate stays the same as before."""
    if not budget:
        return 0
    sign = 1 if budget > 0 else -1
    magnitude = abs(budget)
    points = int(magnitude)
    if random.random() < (magnitude - points):
        points += 1
    return sign * points


def apply_attribute_growth(player: Player, points: int) -> bool:
    """Distributes `points` (positive = growth, negative = age decline) across
    the attributes that matter for the player's position, then recomputes
    `overall` from the resulting attributes. Returns True if anything changed."""
    if not points:
        return False

    position = _player_position(player)
    growable = POSITION_GROWABLE_ATTRS.get(position, ["passing", "physical", "pace"])
    attrs = player.attributes
    potential = int(getattr(player, "potential", 0) or 0) or 99
    step = 1 if points > 0 else -1
    changed = False

    for _ in range(abs(points)):
        if step > 0 and calc_overall(position, attrs.dict()) >= potential:
            break
        field = random.choice(growable)
        current = getattr(attrs, field, None)
        if current is None:
            continue
        new_value = max(1, min(99, current + step))
        if new_value == current:
            continue
        setattr(attrs, field, new_value)
        changed = True

    if changed:
        player.overall = calc_overall(position, attrs.dict())
    return changed


def yearly_growth_target(age: int) -> float:
    """Meta de ganho de overall/ano (jogador que joga e tem potencial),
    compartilhada pelo treino diario (seu time) e pelo motor mensal (CPU)."""
    from config import (
        GROWTH_TARGET_PER_YEAR_U21, GROWTH_TARGET_PER_YEAR_22_25, GROWTH_TARGET_PER_YEAR_26_31,
    )
    if age <= 21:
        return GROWTH_TARGET_PER_YEAR_U21
    if age <= 25:
        return GROWTH_TARGET_PER_YEAR_22_25
    if age <= 31:
        return GROWTH_TARGET_PER_YEAR_26_31
    return 0.0


def age_profile(age: int) -> tuple[int, float]:
    if age <= 21:
        return 85, 0.8
    if age <= 29:
        return 70, 0.5
    return 50, -0.2


def training_modifiers(regimen: str, base_growth: float) -> tuple[int, float]:
    if regimen == "LIGHT":
        return 20, 0.5
    if regimen == "HEAVY" and base_growth > 0:
        return -20, 1.5
    return 0, 1.0


async def process_monthly_growth(world_id: str = "legacy"):
    players = await Player.find(Player.world_id == world_id).to_list()
    results = []

    for player in players:
        base_recovery, base_growth = age_profile(player.age)
        regimen = getattr(player, "training_regimen", "BALANCED") or "BALANCED"
        stamina_mod, growth_mult = training_modifiers(regimen, base_growth)

        current_stamina = int(getattr(player, "stamina", 100) or 100)
        monthly_matches = int(getattr(player, "monthly_matches", 0) or 0)
        monthly_rating = float(getattr(player, "monthly_rating", 0.0) or 0.0)

        if current_stamina < 40:
            growth_budget = 0.0
            recovery = int((base_recovery + stamina_mod) * 0.7)
        else:
            if monthly_matches > 0 and monthly_rating > 0:
                perf_mod = min(1.0, max(0.1, (monthly_rating - 5.0) / 5.0))
            else:
                perf_mod = 0.3

            growth_budget = base_growth * perf_mod * growth_mult if base_growth > 0 else base_growth
            recovery = base_recovery + stamina_mod

        new_stamina = max(0, min(100, current_stamina + recovery))
        potential = int(getattr(player, "potential", 0) or 0) or 99

        growth_points = points_from_budget(growth_budget)
        final_growth = apply_attribute_growth(player, growth_points)
        if not final_growth:
            player.overall = round(float(player.overall or 0), 1)

        previous_market_value = int(getattr(player, "market_value", 0) or 0)
        player.market_value_previous = previous_market_value
        player.market_value = calc_market_value(player.overall, player.age, potential)
        current_moral = float(getattr(player, "moral", 6.5) or 6.5)
        if monthly_matches >= 3:
            current_moral += 0.4
        elif monthly_matches == 0:
            current_moral -= 0.5
        elif monthly_matches == 1:
            current_moral -= 0.2
        if monthly_rating >= 7:
            current_moral += 0.2
        elif monthly_matches > 0 and monthly_rating < 5.8:
            current_moral -= 0.2
        player.moral = max(1.0, min(10.0, round(current_moral, 1)))
        player.stamina = int(new_stamina)
        player.monthly_matches = 0
        player.monthly_rating = 0.0
        await player.replace()

        results.append({
            "player_id": str(player.id),
            "name": player.name,
            "overall": player.overall,
            "stamina": player.stamina,
            "moral": player.moral,
            "market_value": player.market_value,
            "market_value_previous": player.market_value_previous,
            "growth_points": growth_points,
            "regimen": regimen,
        })

    return results
