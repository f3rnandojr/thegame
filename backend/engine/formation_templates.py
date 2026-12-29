from collections import defaultdict


FORMATION_TEMPLATES = {
    "4-3-3": [
        ("GK", 8, 50),
        ("LB", 24, 22), ("CB", 24, 42), ("CB", 24, 58), ("RB", 24, 78),
        ("CM", 45, 34), ("CDM", 41, 50), ("CM", 45, 66),
        ("LW", 72, 24), ("ST", 80, 50), ("RW", 72, 76),
    ],
    "4-4-2": [
        ("GK", 8, 50),
        ("LB", 24, 22), ("CB", 24, 42), ("CB", 24, 58), ("RB", 24, 78),
        ("LW", 48, 24), ("CM", 45, 42), ("CM", 45, 58), ("RW", 48, 76),
        ("ST", 78, 42), ("ST", 78, 58),
    ],
    "4-2-3-1": [
        ("GK", 8, 50),
        ("LB", 24, 22), ("CB", 24, 42), ("CB", 24, 58), ("RB", 24, 78),
        ("CDM", 40, 40), ("CDM", 40, 60),
        ("LW", 62, 24), ("CAM", 62, 50), ("RW", 62, 76),
        ("ST", 80, 50),
    ],
    "3-5-2": [
        ("GK", 8, 50),
        ("CB", 24, 34), ("CB", 23, 50), ("CB", 24, 66),
        ("LW", 48, 18), ("CM", 46, 36), ("CDM", 42, 50), ("CM", 46, 64), ("RW", 48, 82),
        ("ST", 78, 42), ("ST", 78, 58),
    ],
    "5-3-2": [
        ("GK", 8, 50),
        ("LB", 26, 18), ("CB", 23, 34), ("CB", 22, 50), ("CB", 23, 66), ("RB", 26, 82),
        ("CM", 46, 36), ("CDM", 42, 50), ("CM", 46, 64),
        ("ST", 78, 42), ("ST", 78, 58),
    ],
    "4-1-4-1": [
        ("GK", 8, 50),
        ("LB", 24, 22), ("CB", 24, 42), ("CB", 24, 58), ("RB", 24, 78),
        ("CDM", 39, 50),
        ("LW", 54, 24), ("CM", 51, 42), ("CM", 51, 58), ("RW", 54, 76),
        ("ST", 80, 50),
    ],
}

POSITION_ALIASES = {
    "LB": ["LB", "CB", "CDM", "CM"],
    "RB": ["RB", "CB", "CDM", "CM"],
    "CB": ["CB", "LB", "RB", "CDM"],
    "CDM": ["CDM", "CM", "CB", "CAM"],
    "CM": ["CM", "CDM", "CAM", "LW", "RW"],
    "CAM": ["CAM", "CM", "ST", "LW", "RW"],
    "LW": ["LW", "RW", "CAM", "ST", "CM"],
    "RW": ["RW", "LW", "CAM", "ST", "CM"],
    "ST": ["ST", "CAM", "LW", "RW"],
    "GK": ["GK"],
}


def normalize_formation(value) -> str:
    raw = getattr(value, "value", value) or "4-3-3"
    text = str(raw)
    return text if text in FORMATION_TEMPLATES else "4-3-3"


def mirror_slot(slot):
    role, x, y = slot
    return role, 100 - x, y


def player_position_value(player) -> str:
    return getattr(player.position, "value", str(player.position))


def assign_formation_slots(players, formation) -> dict[str, tuple[float, float]]:
    template = list(FORMATION_TEMPLATES[normalize_formation(formation)])
    remaining = list(enumerate(template))
    assignments = {}
    grouped = defaultdict(list)

    for player in players:
        grouped[player_position_value(player)].append(player)

    ordered_players = []
    for position in ["GK", "LB", "CB", "RB", "CDM", "CM", "CAM", "LW", "ST", "RW"]:
        ordered_players.extend(grouped.get(position, []))
    ordered_players.extend(p for p in players if p not in ordered_players)

    for player in ordered_players:
        position = player_position_value(player)
        candidates = POSITION_ALIASES.get(position, [position])
        chosen = None

        for wanted in candidates:
            chosen = next((item for item in remaining if item[1][0] == wanted), None)
            if chosen:
                break

        if chosen is None and remaining:
            chosen = remaining[0]

        if chosen is None:
            assignments[str(player.id)] = (50.0, 50.0)
            continue

        remaining.remove(chosen)
        _, (_, x, y) = chosen
        assignments[str(player.id)] = (float(x), float(y))

    return assignments
