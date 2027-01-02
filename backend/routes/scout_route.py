import time
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from config import SCOUT_BUILTIN_PRESETS
from models.player import Player, PlayerStatus
from models.scout import ScoutPreset, ScoutWatchlistEntry
from models.team import Team

router = APIRouter(prefix="/scout", tags=["scout"])

STAT_FIELDS = {
    "minutes_played", "goals", "assists", "rating_average", "tackles_completed",
    "pass_accuracy", "shots", "fouls_committed", "yellow_cards", "red_cards",
    "save_percentage", "clean_sheets", "matches_played",
}
PER90_FIELDS = {"goals", "assists", "tackles_completed", "shots", "fouls_committed"}


def _availability_match(availability: Optional[str]) -> dict:
    if availability == "venda":
        return {"listed_for_transfer": True, "owner_team_id": None, "status": PlayerStatus.CONTRATADO.value}
    if availability == "emprestimo":
        return {"listed_for_loan": True, "owner_team_id": None, "status": PlayerStatus.CONTRATADO.value}
    if availability == "livre":
        return {"status": PlayerStatus.LIVRE.value}
    return {}


@router.get("/search")
async def scout_search(
    world_id: str = Query("legacy"),
    exclude_team_id: Optional[str] = None,
    position: Optional[str] = None,
    age_min: Optional[int] = None,
    age_max: Optional[int] = None,
    country: Optional[str] = None,
    division: Optional[int] = None,
    overall_min: Optional[int] = None,
    overall_max: Optional[int] = None,
    potential_min: Optional[int] = None,
    potential_max: Optional[int] = None,
    value_min: Optional[int] = None,
    value_max: Optional[int] = None,
    wage_min: Optional[int] = None,
    wage_max: Optional[int] = None,
    contract_months_max: Optional[int] = None,
    availability: Optional[str] = None,
    min_minutes: int = 0,
    per90: bool = False,
    sort_by: str = "overall",
    sort_dir: int = -1,
    page: int = 1,
    page_size: int = 50,
):
    start = time.perf_counter()
    page = max(1, page)
    page_size = max(1, min(100, page_size))

    match: dict = {"world_id": world_id, "is_retired": {"$ne": True}}
    if exclude_team_id:
        match["team_id"] = {"$ne": exclude_team_id}
    if position:
        match["position"] = position.upper()
    if age_min is not None or age_max is not None:
        match["age"] = {}
        if age_min is not None:
            match["age"]["$gte"] = age_min
        if age_max is not None:
            match["age"]["$lte"] = age_max
    if overall_min is not None or overall_max is not None:
        match["overall"] = {}
        if overall_min is not None:
            match["overall"]["$gte"] = overall_min
        if overall_max is not None:
            match["overall"]["$lte"] = overall_max
    if potential_min is not None or potential_max is not None:
        match["potential"] = {}
        if potential_min is not None:
            match["potential"]["$gte"] = potential_min
        if potential_max is not None:
            match["potential"]["$lte"] = potential_max
    if value_min is not None or value_max is not None:
        match["market_value"] = {}
        if value_min is not None:
            match["market_value"]["$gte"] = value_min
        if value_max is not None:
            match["market_value"]["$lte"] = value_max
    if wage_min is not None or wage_max is not None:
        match["salary"] = {}
        if wage_min is not None:
            match["salary"]["$gte"] = wage_min
        if wage_max is not None:
            match["salary"]["$lte"] = wage_max
    if contract_months_max is not None:
        import datetime
        limit_date = datetime.datetime.utcnow() + datetime.timedelta(days=30 * contract_months_max)
        match["contract_end"] = {"$lte": limit_date}
    match.update(_availability_match(availability))

    if country or division is not None:
        team_match: dict = {"world_id": world_id}
        if country:
            team_match["country"] = country
        if division is not None:
            team_match["division"] = division
        team_col = Team.get_pymongo_collection()
        team_ids = [str(t["_id"]) async for t in team_col.find(team_match, {"_id": 1})]
        match["team_id"] = {"$in": team_ids}

    pipeline: list = [{"$match": match}]

    pipeline.append({
        "$lookup": {
            "from": "player_stats",
            "let": {"pid": {"$toString": "$_id"}},
            "pipeline": [
                {"$match": {"$expr": {"$and": [
                    {"$eq": ["$player_id", "$$pid"]},
                    {"$eq": ["$world_id", world_id]},
                ]}}},
            ],
            "as": "stats",
        },
    })
    pipeline.append({"$unwind": {"path": "$stats", "preserveNullAndEmptyArrays": True}})

    pipeline.append({
        "$addFields": {
            "s_minutes": {"$ifNull": ["$stats.season_stats.minutes_played", 0]},
            "s_matches": {"$ifNull": ["$stats.season_stats.matches_played", 0]},
            "s_goals": {"$ifNull": ["$stats.season_stats.goals", 0]},
            "s_assists": {"$ifNull": ["$stats.season_stats.assists", 0]},
            "s_rating_average": {"$ifNull": ["$stats.season_stats.rating_average", 0]},
            "s_tackles_completed": {"$ifNull": ["$stats.season_stats.tackles_completed", 0]},
            "s_pass_accuracy": {"$ifNull": ["$stats.season_stats.pass_accuracy", 0]},
            "s_shots": {"$ifNull": ["$stats.season_stats.shots", 0]},
            "s_fouls_committed": {"$ifNull": ["$stats.season_stats.fouls_committed", 0]},
            "s_yellow_cards": {"$ifNull": ["$stats.season_stats.yellow_cards", 0]},
            "s_red_cards": {"$ifNull": ["$stats.season_stats.red_cards", 0]},
            "s_save_percentage": {"$ifNull": ["$stats.season_stats.save_percentage", 0]},
            "s_clean_sheets": {"$ifNull": ["$stats.season_stats.clean_sheets", 0]},
        },
    })

    if min_minutes > 0:
        pipeline.append({"$match": {"s_minutes": {"$gte": min_minutes}}})

    if per90:
        p90_fields = {}
        for f in PER90_FIELDS:
            p90_fields[f"p90_{f}"] = {
                "$cond": [
                    {"$gt": ["$s_minutes", 0]},
                    {"$multiply": [{"$divide": [f"$s_{f}", "$s_minutes"]}, 90]},
                    0,
                ],
            }
        pipeline.append({"$addFields": p90_fields})

    pipeline.append({
        "$lookup": {
            "from": "teams",
            "let": {"tid": "$team_id"},
            "pipeline": [
                {"$match": {"$expr": {"$and": [
                    {"$eq": [{"$toString": "$_id"}, "$$tid"]},
                    {"$eq": ["$world_id", world_id]},
                ]}}},
            ],
            "as": "team",
        },
    })
    pipeline.append({"$unwind": {"path": "$team", "preserveNullAndEmptyArrays": True}})

    sort_field_map = {
        "overall": "overall", "potential": "potential", "age": "age",
        "market_value": "market_value", "salary": "salary",
        "minutes_played": "s_minutes", "matches_played": "s_matches",
        "goals": f"{'p90_' if per90 else 's_'}goals",
        "assists": f"{'p90_' if per90 else 's_'}assists",
        "rating_average": "s_rating_average",
        "tackles_completed": f"{'p90_' if per90 else 's_'}tackles_completed",
        "pass_accuracy": "s_pass_accuracy",
        "shots": f"{'p90_' if per90 else 's_'}shots",
        "fouls_committed": f"{'p90_' if per90 else 's_'}fouls_committed",
        "yellow_cards": "s_yellow_cards",
        "red_cards": "s_red_cards",
        "save_percentage": "s_save_percentage",
        "clean_sheets": "s_clean_sheets",
    }
    sort_field = sort_field_map.get(sort_by, "overall")
    sort_dir = 1 if int(sort_dir) >= 0 else -1

    pipeline.append({
        "$facet": {
            "data": [
                {"$sort": {sort_field: sort_dir, "_id": 1}},
                {"$skip": (page - 1) * page_size},
                {"$limit": page_size},
            ],
            "total": [{"$count": "n"}],
        },
    })

    col = Player.get_pymongo_collection()
    raw = await col.aggregate(pipeline).to_list(length=1)
    data = raw[0]["data"] if raw else []
    total = raw[0]["total"][0]["n"] if raw and raw[0]["total"] else 0

    watchlist_ids = {
        w.player_id for w in await ScoutWatchlistEntry.find(ScoutWatchlistEntry.world_id == world_id).to_list()
    }

    results = []
    for d in data:
        pid = str(d["_id"])
        team = d.get("team") or {}
        item = {
            "id": pid,
            "name": d.get("name"),
            "age": d.get("age"),
            "nationality": d.get("nationality"),
            "position": d.get("position"),
            "overall": d.get("overall"),
            "potential": d.get("potential"),
            "market_value": d.get("market_value"),
            "salary": d.get("salary"),
            "contract_end": d.get("contract_end").isoformat() if d.get("contract_end") else None,
            "status": d.get("status"),
            "team_id": d.get("team_id"),
            "team_name": team.get("name", ""),
            "team_country": team.get("country", ""),
            "listed_for_loan": bool(d.get("listed_for_loan")),
            "listed_for_transfer": bool(d.get("listed_for_transfer")),
            "in_watchlist": pid in watchlist_ids,
            "minutes_played": d.get("s_minutes", 0),
            "matches_played": d.get("s_matches", 0),
            "rating_average": d.get("s_rating_average", 0),
            "pass_accuracy": d.get("s_pass_accuracy", 0),
            "save_percentage": d.get("s_save_percentage", 0),
            "clean_sheets": d.get("s_clean_sheets", 0),
            "yellow_cards": d.get("s_yellow_cards", 0),
            "red_cards": d.get("s_red_cards", 0),
        }
        prefix = "p90_" if per90 else "s_"
        for f in PER90_FIELDS:
            item[f] = d.get(f"{prefix}{f}", 0)
        results.append(item)

    elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
    return {
        "results": results,
        "total": total,
        "page": page,
        "page_size": page_size,
        "query_time_ms": elapsed_ms,
    }


@router.get("/presets")
async def list_presets(world_id: str = Query("legacy")):
    custom = await ScoutPreset.find(ScoutPreset.world_id == world_id).to_list()
    return {
        "builtin": SCOUT_BUILTIN_PRESETS,
        "custom": [{"id": str(p.id), "name": p.name, "filters": p.filters} for p in custom],
    }


class SavePresetRequest(BaseModel):
    world_id: str = "legacy"
    name: str
    filters: dict


@router.post("/presets")
async def save_preset(req: SavePresetRequest):
    if not req.name.strip():
        raise HTTPException(400, "Nome do perfil obrigatorio")
    preset = ScoutPreset(world_id=req.world_id, name=req.name.strip(), filters=req.filters)
    await preset.insert()
    return {"id": str(preset.id), "name": preset.name, "filters": preset.filters}


@router.delete("/presets/{preset_id}")
async def delete_preset(preset_id: str, world_id: str = Query("legacy")):
    preset = await ScoutPreset.get(preset_id)
    if not preset or preset.world_id != world_id:
        raise HTTPException(404, "Perfil nao encontrado")
    await preset.delete()
    return {"ok": True}


@router.get("/watchlist")
async def get_watchlist(world_id: str = Query("legacy")):
    entries = await ScoutWatchlistEntry.find(ScoutWatchlistEntry.world_id == world_id).to_list()
    return {"player_ids": [e.player_id for e in entries]}


class WatchlistToggleRequest(BaseModel):
    world_id: str = "legacy"
    watch: bool


@router.post("/watchlist/{player_id}")
async def toggle_watchlist(player_id: str, req: WatchlistToggleRequest):
    existing = await ScoutWatchlistEntry.find_one(
        ScoutWatchlistEntry.world_id == req.world_id, ScoutWatchlistEntry.player_id == player_id,
    )
    if req.watch:
        if not existing:
            await ScoutWatchlistEntry(world_id=req.world_id, player_id=player_id).insert()
    else:
        if existing:
            await existing.delete()
    return {"ok": True, "watching": req.watch}
