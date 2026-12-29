import random

# Attribute ranges [min, max] calibrated so the resulting OVR sits around the Série B profile:
# most starters in the lower divisions are roughly 68-71 OVR, with only a few standout players
# reaching 72-74 depending on role and tactical function.

_BASE_TEMPLATES: dict[str, dict[str, tuple[int, int]]] = {
    "GK": {
        "pace":         (40, 55), "passing":      (40, 55), "dribbling":    (30, 45),
        "shooting":     (20, 35), "defending":    (25, 40), "tackling":     (20, 35),
        "aerial":       (55, 68), "physical":     (55, 68), "stamina":      (55, 68),
        "composure":    (60, 74), "positioning":  (55, 68),
        "reflexes":     (65, 75), "handling":     (65, 75), "distribution": (55, 68),
    },
    "CB": {
        "pace":         (48, 62), "passing":      (45, 58), "dribbling":    (38, 50),
        "shooting":     (35, 48), "defending":    (68, 76), "tackling":     (68, 76),
        "aerial":       (65, 74), "physical":     (65, 74), "stamina":      (58, 68),
        "composure":    (60, 70), "positioning":  (60, 70),
    },
    "LB": {
        "pace":         (65, 74), "passing":      (58, 68), "dribbling":    (55, 65),
        "shooting":     (38, 50), "defending":    (60, 70), "tackling":     (62, 72),
        "aerial":       (50, 62), "physical":     (58, 68), "stamina":      (62, 72),
        "composure":    (55, 65), "positioning":  (55, 65),
    },
    "RB": {
        "pace":         (65, 74), "passing":      (58, 68), "dribbling":    (55, 65),
        "shooting":     (38, 50), "defending":    (60, 70), "tackling":     (62, 72),
        "aerial":       (50, 62), "physical":     (58, 68), "stamina":      (62, 72),
        "composure":    (55, 65), "positioning":  (55, 65),
    },
    "CDM": {
        "pace":         (50, 62), "passing":      (60, 70), "dribbling":    (50, 62),
        "shooting":     (40, 52), "defending":    (65, 74), "tackling":     (65, 74),
        "aerial":       (55, 66), "physical":     (60, 70), "stamina":      (65, 74),
        "composure":    (60, 70), "positioning":  (60, 70),
    },
    "CM": {
        "pace":         (55, 66), "passing":      (65, 74), "dribbling":    (60, 70),
        "shooting":     (48, 60), "defending":    (50, 62), "tackling":     (52, 64),
        "aerial":       (48, 60), "physical":     (55, 66), "stamina":      (65, 74),
        "composure":    (65, 74), "positioning":  (62, 72),
    },
    "CAM": {
        "pace":         (60, 70), "passing":      (68, 76), "dribbling":    (68, 76),
        "shooting":     (60, 70), "defending":    (35, 48), "tackling":     (35, 48),
        "aerial":       (45, 58), "physical":     (50, 62), "stamina":      (58, 68),
        "composure":    (65, 74), "positioning":  (65, 74),
    },
    "LW": {
        "pace":         (68, 76), "passing":      (60, 70), "dribbling":    (68, 76),
        "shooting":     (60, 70), "defending":    (30, 44), "tackling":     (30, 44),
        "aerial":       (45, 58), "physical":     (50, 62), "stamina":      (60, 70),
        "composure":    (58, 68), "positioning":  (62, 72),
    },
    "RW": {
        "pace":         (68, 76), "passing":      (60, 70), "dribbling":    (68, 76),
        "shooting":     (60, 70), "defending":    (30, 44), "tackling":     (30, 44),
        "aerial":       (45, 58), "physical":     (50, 62), "stamina":      (60, 70),
        "composure":    (58, 68), "positioning":  (62, 72),
    },
    "ST": {
        "pace":         (65, 74), "passing":      (52, 64), "dribbling":    (58, 68),
        "shooting":     (68, 76), "defending":    (28, 42), "tackling":     (28, 42),
        "aerial":       (58, 68), "physical":     (62, 72), "stamina":      (58, 68),
        "composure":    (65, 74), "positioning":  (68, 76),
    },
}

_ROLE_ADJUSTMENTS: dict[str, dict[str, dict[str, int]]] = {
    "GK": {
        "traditional_keeper": {"reflexes": 8, "handling": 6, "distribution": -4, "composure": 4},
        "distributor": {"distribution": 8, "passing": 6, "composure": 4, "reflexes": -2},
    },
    "CB": {
        "stopper": {"defending": 8, "tackling": 8, "aerial": 6, "physical": 5, "pace": -4},
        "libero": {"passing": 7, "pace": 7, "positioning": 5, "defending": 2, "dribbling": 4},
    },
    "LB": {
        "attacking_fullback": {"pace": 8, "dribbling": 8, "passing": 6, "shooting": 5, "defending": -4, "tackling": -3},
        "defensive_fullback": {"defending": 8, "tackling": 8, "physical": 4, "pace": 2, "passing": -2},
        "inverted_fullback": {"dribbling": 8, "passing": 7, "pace": 5, "defending": -2, "tackling": -3},
    },
    "RB": {
        "attacking_fullback": {"pace": 8, "dribbling": 8, "passing": 6, "shooting": 5, "defending": -4, "tackling": -3},
        "defensive_fullback": {"defending": 8, "tackling": 8, "physical": 4, "pace": 2, "passing": -2},
        "inverted_fullback": {"dribbling": 8, "passing": 7, "pace": 5, "defending": -2, "tackling": -3},
    },
    "CDM": {
        "defensive": {"defending": 8, "tackling": 8, "stamina": 5, "passing": 2, "pace": -2},
        "ball_winner": {"tackling": 10, "physical": 7, "defending": 6, "pace": 2, "passing": -3},
        "deep_lying_playmaker": {"passing": 9, "composure": 6, "positioning": 5, "defending": 3, "tackling": -2},
    },
    "CM": {
        "box_to_box": {"stamina": 8, "physical": 7, "tackling": 5, "passing": 3, "pace": 3},
        "ritmista": {"passing": 9, "composure": 6, "positioning": 5, "pace": 3, "defending": -2},
        "advanced_playmaker": {"passing": 8, "dribbling": 7, "shooting": 4, "composure": 5, "defending": -3},
        "armador_ofensivo": {"passing": 10, "dribbling": 6, "composure": 6, "shooting": 3, "defending": -2},
    },
    "CAM": {
        "advanced_playmaker": {"passing": 9, "dribbling": 9, "shooting": 5, "composure": 6, "defending": -3},
        "armador_ofensivo": {"passing": 10, "dribbling": 7, "composure": 6, "shooting": 4, "defending": -4},
    },
    "LW": {
        "wide_forward": {"pace": 8, "dribbling": 8, "shooting": 5, "passing": 3, "defending": -4},
        "target_man": {"shooting": 7, "aerial": 8, "physical": 6, "positioning": 6, "pace": -2},
        "false_nine": {"dribbling": 8, "passing": 8, "shooting": 5, "composure": 6, "defending": -3},
    },
    "RW": {
        "wide_forward": {"pace": 8, "dribbling": 8, "shooting": 5, "passing": 3, "defending": -4},
        "target_man": {"shooting": 7, "aerial": 8, "physical": 6, "positioning": 6, "pace": -2},
        "false_nine": {"dribbling": 8, "passing": 8, "shooting": 5, "composure": 6, "defending": -3},
    },
    "ST": {
        "target_man": {"shooting": 8, "aerial": 8, "physical": 6, "positioning": 7, "pace": -1},
        "false_nine": {"dribbling": 8, "passing": 7, "shooting": 5, "composure": 6, "defending": -2},
        "wide_forward": {"pace": 8, "dribbling": 7, "shooting": 5, "passing": 3, "aerial": -2},
    },
}

_MONTHLY_SALARY_TEMPLATES: dict[str, tuple[int, int]] = {
    "GK":  (35_000, 75_000),
    "CB":  (30_000, 70_000),
    "LB":  (28_000, 65_000),
    "RB":  (28_000, 65_000),
    "CDM": (35_000, 78_000),
    "CM":  (40_000, 90_000),
    "CAM": (50_000, 110_000),
    "LW":  (45_000, 100_000),
    "RW":  (45_000, 100_000),
    "ST":  (55_000, 120_000),
}


def _apply_role_adjustments(position: str, role: str | None, template: dict[str, tuple[int, int]]) -> dict[str, int]:
    adjusted = {attr: random.randint(lo, hi) for attr, (lo, hi) in template.items()}
    if not role:
        return adjusted

    role_adjustments = _ROLE_ADJUSTMENTS.get(position.upper(), {}).get(role)
    if not role_adjustments:
        return adjusted

    for attr, delta in role_adjustments.items():
        if attr not in adjusted:
            continue
        adjusted[attr] = max(1, min(99, adjusted[attr] + delta))

    return adjusted


def get_position_template(position: str, role: str | None = None) -> dict[str, int] | None:
    """
    Returns a randomized Série B attribute dict for the given position and tactical role.
    Values are tuned around the lower-division profile: most starters sit around 68-71 OVR.
    """
    template = _BASE_TEMPLATES.get(position.upper())
    if template is None:
        return None
    return _apply_role_adjustments(position, role, template)


def get_position_salary_template(position: str, role: str | None = None) -> int | None:
    salary_range = _MONTHLY_SALARY_TEMPLATES.get(position.upper())
    if salary_range is None:
        return None
    lo, hi = salary_range
    base = round(random.randint(lo, hi) / 1000) * 1000

    if role and position.upper() in {"LB", "RB", "CDM", "CM", "CAM", "LW", "RW", "ST"}:
        if role in {"attacking_fullback", "wide_forward", "advanced_playmaker", "armador_ofensivo", "target_man", "false_nine"}:
            base = int(base * 1.08)
        elif role in {"defensive_fullback", "defensive", "ball_winner"}:
            base = int(base * 0.92)

    return base
