from fastapi import APIRouter, HTTPException, Query
from typing import Optional
from models.player_stats import PlayerStats, SeasonStats
from models.player import Player

router = APIRouter(prefix="/player-stats", tags=["player_stats"])

SORTABLE = {
    "rating_average":    "season_stats.rating_average",
    "goals":             "season_stats.goals",
    "assists":           "season_stats.assists",
    "tackles_completed": "season_stats.tackles_completed",
    "pass_accuracy":     "season_stats.pass_accuracy",
    "fouls_committed":   "season_stats.fouls_committed",
    "shots":             "season_stats.shots",
    "saves":             "season_stats.saves",
    "matches_played":    "season_stats.matches_played",
}


@router.get("")
async def list_player_stats(
    position: Optional[str] = Query(None),
    team_id:  Optional[str] = Query(None),
    sort_by:  str           = Query("rating_average"),
    limit:    int           = Query(50, ge=1, le=200),
    year:     Optional[int] = Query(None),
    world_id: str = Query("legacy"),
):
    query = {"world_id": world_id}
    if position:
        query["position"] = position
    if team_id:
        # current_team_id no PlayerStats so e atualizado quando o jogador
        # entra em campo; para um recem-contratado/emprestado que ainda nao
        # jogou pelo novo clube, ele fica parado no time anterior. Resolve
        # pelo elenco atual (Player.team_id) em vez desse campo, para nao
        # esconder minutos ja jogados por transferencias/emprestimos.
        roster_ids = [
            str(p.id) for p in await Player.find(
                Player.team_id == team_id, Player.world_id == world_id,
            ).to_list()
        ]
        query["player_id"] = {"$in": roster_ids}

    sort_field = SORTABLE.get(sort_by, "season_stats.rating_average")

    results = await PlayerStats.find(query).sort(
        [(sort_field, -1)]
    ).limit(limit).to_list()

    output = []
    for r in results:
        d = r.dict()
        if year:
            entries = [e for e in r.match_history if e.date.year == year]
            if not entries:
                d["season_stats"] = SeasonStats().dict()
            else:
                matches = len(entries)
                total_min = sum(e.minutes_played for e in entries)
                rating_avg = round(
                    sum(e.rating * e.minutes_played for e in entries) / total_min, 2
                ) if total_min > 0 else round(sum(e.rating for e in entries) / matches, 2)
                d["season_stats"] = {
                    **d.get("season_stats", {}),
                    "matches_played": matches,
                    "rating_average": rating_avg,
                    "goals":        sum(e.goals   for e in entries),
                    "assists":      sum(e.assists  for e in entries),
                    "minutes_played": total_min,
                    "yellow_cards": sum(1 for e in entries if e.yellow_card),
                    "red_cards":    sum(1 for e in entries if e.red_card),
                }
        output.append(d)

    return output


@router.get("/{player_name}")
async def get_player_stats(player_name: str, world_id: str = Query("legacy")):
    ps = await PlayerStats.find_one(PlayerStats.player_name == player_name, PlayerStats.world_id == world_id)
    if not ps:
        raise HTTPException(404, f"Estatísticas não encontradas para: {player_name}")
    return ps.dict()
