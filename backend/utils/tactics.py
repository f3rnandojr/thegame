from models.player import Player, Position


DEFENSE_POSITIONS = {Position.CB, Position.LB, Position.RB}
MIDFIELD_POSITIONS = {Position.CDM, Position.CM, Position.CAM}
FORWARD_POSITIONS = {Position.LW, Position.RW, Position.ST}

VALID_FORMATIONS = {"4-3-3", "4-4-2", "4-2-3-1", "3-5-2", "5-3-2", "4-1-4-1"}

POSITION_ORDER = {
    Position.GK: 0,
    Position.LB: 10,
    Position.CB: 11,
    Position.RB: 12,
    Position.CDM: 20,
    Position.CM: 21,
    Position.CAM: 22,
    Position.LW: 30,
    Position.ST: 31,
    Position.RW: 32,
}


def detect_formation(players: list[Player], fallback: str = "4-4-2") -> str:
    defenders = sum(1 for p in players if p.position in DEFENSE_POSITIONS)
    midfielders = sum(1 for p in players if p.position in MIDFIELD_POSITIONS)
    forwards = sum(1 for p in players if p.position in FORWARD_POSITIONS)

    detected = f"{defenders}-{midfielders}-{forwards}"
    if detected in VALID_FORMATIONS:
        return detected

    if defenders == 4 and midfielders >= 4 and forwards <= 2:
        return "4-4-2"
    if defenders == 4 and midfielders <= 3 and forwards >= 3:
        return "4-3-3"
    if defenders == 3 and midfielders >= 5:
        return "3-5-2"
    if defenders >= 5:
        return "5-3-2"
    return fallback if fallback in VALID_FORMATIONS else "4-4-2"


def sort_players_for_formation(players: list[Player]) -> list[Player]:
    return sorted(players, key=lambda p: (POSITION_ORDER.get(p.position, 99), -(p.overall or 0), p.name))


async def players_from_ids(player_ids: list[str]) -> list[Player]:
    players = []
    for player_id in player_ids:
        player = await Player.get(player_id)
        if player:
            players.append(player)
    return players

