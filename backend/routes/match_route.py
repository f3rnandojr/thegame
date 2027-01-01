import asyncio
import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from beanie import BulkWriter
from models.team  import Team
from models.player import Player
from models.match import Match, MatchInstructions, MatchResult
from models.user_team import UserTeam
from engine.simulation import simulate_match
from services.world_scope import get_in_world

router = APIRouter(prefix="/match", tags=["match"])

LIVE_MATCH_SESSIONS: dict[str, dict] = {}


async def update_player_stats(match, home_team, away_team, pass_stats, current_round: Optional[int] = None,
                               player_cache: Optional[dict] = None):
    """player_cache, quando informado (chave = str(player.id)), evita a
    releitura de Player no banco: usa os objetos ja carregados em lote pelo
    avanco de dia (services/match_day_cache.py) e acumula as gravacoes em um
    unico BulkWriter em vez de 1 insert/replace por jogador."""
    from models.player_stats import PlayerStats, MatchEntry, SeasonStats

    home_name = home_team.name
    away_name = away_team.name
    world_id = getattr(match, "world_id", "legacy") or "legacy"

    player_events = {}
    for event in match.events:
        if not event.player_name:
            continue
        name = event.player_name
        if name not in player_events:
            player_events[name] = {
                "goals": 0, "assists": 0, "tackles": 0,
                "fouls": 0, "yellow_card": False, "red_card": False,
                "yellow_cards": 0, "red_card_detail": "",
                "shots": 0, "saves": 0,
                "penalties_saved": 0, "penalties_scored": 0, "penalties_missed": 0,
                "team": event.team,
            }
        if event.type == "goal":        player_events[name]["goals"] += 1
        if event.type == "assist":      player_events[name]["assists"] += 1
        if event.type == "tackle":      player_events[name]["tackles"] += 1
        if event.type == "foul":        player_events[name]["fouls"] += 1
        if event.type == "yellow_card":
            player_events[name]["yellow_card"] = True
            player_events[name]["yellow_cards"] += 1
        if event.type == "red_card":
            player_events[name]["red_card"] = True
            player_events[name]["red_card_detail"] = event.detail or "direct_red"
        if event.type == "shot":        player_events[name]["shots"] += 1
        if event.type == "save":
            player_events[name]["saves"] += 1
            is_penalty_save = any(
                e.type == "penalty" and e.minute == event.minute
                for e in match.events
            )
            if is_penalty_save:
                player_events[name]["penalties_saved"] += 1
        if event.type == "penalty":
            pen_minute = event.minute
            pen_team   = event.team
            is_scored  = any(
                e.type == "goal" and e.minute == pen_minute
                and e.team == pen_team and e.player_name == name
                for e in match.events
            )
            if is_scored:
                player_events[name]["penalties_scored"] += 1
            else:
                player_events[name]["penalties_missed"] += 1

    from models.player import Player
    from models.league import League
    from models.game_state import GameState
    if player_cache is not None:
        team_ids = {str(home_team.id), str(away_team.id)}
        all_players = [p for p in player_cache.values() if p.team_id in team_ids]
    else:
        all_players = await Player.find(
            {
                "team_id": {"$in": [str(home_team.id), str(away_team.id)]},
                "world_id": world_id,
            }
        ).to_list()
    player_map = {p.name: p for p in all_players}
    season_year = None
    if getattr(match, "league_id", None):
        league = await get_in_world(League, match.league_id, world_id)
        if league:
            try:
                season_year = int(str(league.season)[:4])
            except (TypeError, ValueError):
                season_year = None
    if season_year is None:
        state = await GameState.find_one(GameState.world_id == world_id)
        season_year = int(state.current_season) if state else None

    # Todas as gravacoes de jogador desta partida (lesao, PlayerStats,
    # suspensao disciplinar, fitness pos-jogo) num unico BulkWriter: 1
    # round-trip ao banco em vez de 1 por jogador.
    # BulkWriter nao mistura colecoes: um para Player (lesao, suspensao
    # disciplinar, fitness pos-jogo) e outro para PlayerStats.
    async with BulkWriter() as bw_players, BulkWriter() as bw_stats:
        injured_names = {event.player_name for event in match.events if event.type == "injury" and event.player_name}
        for injured_name in injured_names:
            injured_player = player_map.get(injured_name)
            if injured_player:
                injured_player.injuries_this_season = int(injured_player.injuries_this_season or 0) + 1
                await injured_player.replace(bulk_writer=bw_players)

        for name, rating in (match.player_ratings or {}).items():
            if name in player_events:
                continue
            player = player_map.get(name)
            if not player:
                continue
            player_events[name] = {
                "goals": 0, "assists": 0, "tackles": 0,
                "fouls": 0, "yellow_card": False, "red_card": False,
                "yellow_cards": 0, "red_card_detail": "",
                "shots": 0, "saves": 0,
                "penalties_saved": 0, "penalties_scored": 0, "penalties_missed": 0,
                "team": "home" if player.team_id == str(home_team.id) else "away",
            }

        # GK-specific stats: goals_conceded, clean_sheet, save_percentage
        for name, ev_data in player_events.items():
            player = player_map.get(name)
            if not player or player.position.value != "GK":
                continue
            if player.team_id == str(home_team.id):
                goals_conceded = match.score.away
            else:
                goals_conceded = match.score.home
            clean_sheet = goals_conceded == 0
            saves = ev_data["saves"]
            total_faced = saves + goals_conceded
            save_pct = round(saves / total_faced * 100, 1) if total_faced > 0 else 0.0
            ev_data["goals_conceded"] = goals_conceded
            ev_data["clean_sheet"]    = clean_sheet
            ev_data["save_percentage"] = save_pct

        # PlayerStats existentes: 1 consulta em lote (por player_id) em vez de
        # 1 find_one por jogador.
        player_ids_for_stats = [
            str(player_map[name].id) for name in player_events if player_map.get(name)
        ]
        existing_stats_by_player_id = {}
        if player_ids_for_stats:
            for stats_doc in await PlayerStats.find(
                {"player_id": {"$in": player_ids_for_stats}, "world_id": world_id}
            ).to_list():
                existing_stats_by_player_id[stats_doc.player_id] = stats_doc

        for name, events in player_events.items():
            rating    = match.player_ratings.get(name, 6.0)
            ps        = pass_stats.get(name, {})
            attempted = ps.get("attempted", 0)
            completed = ps.get("completed", 0)
            accuracy  = ps.get("accuracy", 0.0)

            player        = player_map.get(name)
            team_id       = player.team_id if player else None
            position      = player.position.value if player and player.position else None
            tactical_role = player.tactical_role.value if player and player.tactical_role else None
            player_id     = str(player.id) if player else None
            is_gk         = position == "GK"

            opponent = away_name if events["team"] == "home" else home_name

            minutes = 90
            for ev in match.events:
                if ev.type == "substitution" and ev.detail:
                    saiu = ev.detail.split(";")[0].replace("Saiu: ", "").strip()
                    if saiu == name:
                        minutes = ev.minute
                        break
                    if ev.player_name == name:
                        minutes = 90 - ev.minute
                        break

            entry = MatchEntry(
                match_id=str(match.id),
                season=season_year,
                opponent=opponent,
                date=match.played_at,
                rating=rating,
                goals=events["goals"],
                assists=events["assists"],
                tackles=events["tackles"],
                fouls=events["fouls"],
                yellow_card=events["yellow_card"],
                red_card=events["red_card"],
                passes_attempted=attempted,
                passes_completed=completed,
                pass_accuracy=accuracy,
                minutes_played=minutes,
                saves=events["saves"],
                goals_conceded=events.get("goals_conceded", 0) if is_gk else 0,
                clean_sheet=events.get("clean_sheet", False) if is_gk else False,
                penalties_saved=events["penalties_saved"] if is_gk else 0,
                penalties_scored=events["penalties_scored"] if not is_gk else 0,
                penalties_missed=events["penalties_missed"] if not is_gk else 0,
            )

            if player_id:
                existing = existing_stats_by_player_id.get(player_id)
            else:
                existing = await PlayerStats.find_one(
                    PlayerStats.player_name == name,
                    PlayerStats.current_team_id == team_id,
                    PlayerStats.world_id == world_id,
                )

            if not existing:
                stats = SeasonStats(
                    matches_played=1,
                    minutes_played=minutes,
                    goals=events["goals"],
                    assists=events["assists"],
                    rating_average=rating,
                    rating_last_match=rating,
                    tackles_completed=events["tackles"],
                    fouls_committed=events["fouls"],
                    yellow_cards=1 if events["yellow_card"] else 0,
                    red_cards=1 if events["red_card"] else 0,
                    passes_attempted=attempted,
                    passes_completed=completed,
                    pass_accuracy=accuracy,
                    shots=events["shots"],
                    saves=events["saves"],
                    goals_conceded=events.get("goals_conceded", 0) if is_gk else 0,
                    clean_sheets=1 if (is_gk and events.get("clean_sheet", False)) else 0,
                    save_percentage=events.get("save_percentage", 0.0) if is_gk else 0.0,
                    penalties_saved=events["penalties_saved"] if is_gk else 0,
                    penalties_scored=events["penalties_scored"] if not is_gk else 0,
                    penalties_missed=events["penalties_missed"] if not is_gk else 0,
                )
                await PlayerStats.insert_one(
                    PlayerStats(
                        world_id=world_id,
                        player_id=player_id,
                        player_name=name,
                        current_team_id=team_id,
                        position=position,
                        tactical_role=tactical_role,
                        season_stats=stats,
                        match_history=[entry],
                    ),
                    bulk_writer=bw_stats,
                )
            else:
                prev_minutes = existing.season_stats.minutes_played
                new_avg = round(
                    (existing.season_stats.rating_average * prev_minutes + rating * minutes)
                    / (prev_minutes + minutes), 2
                ) if (prev_minutes + minutes) > 0 else rating
                s = existing.season_stats
                s.matches_played     += 1
                s.minutes_played     += minutes
                s.goals              += events["goals"]
                s.assists            += events["assists"]
                s.rating_average      = new_avg
                s.rating_last_match   = rating
                s.tackles_completed  += events["tackles"]
                s.fouls_committed    += events["fouls"]
                s.yellow_cards       += 1 if events["yellow_card"] else 0
                s.red_cards          += 1 if events["red_card"] else 0
                s.passes_attempted   += attempted
                s.passes_completed   += completed
                s.pass_accuracy       = round(
                    s.passes_completed / s.passes_attempted * 100, 1
                ) if s.passes_attempted > 0 else 0.0
                s.shots              += events["shots"]
                s.saves              += events["saves"]
                if is_gk:
                    s.goals_conceded  += events.get("goals_conceded", 0)
                    s.clean_sheets    += 1 if events.get("clean_sheet", False) else 0
                    s.penalties_saved += events["penalties_saved"]
                    total_faced = s.saves + s.goals_conceded
                    s.save_percentage = round(
                        s.saves / total_faced * 100, 1
                    ) if total_faced > 0 else 0.0
                else:
                    s.penalties_scored += events["penalties_scored"]
                    s.penalties_missed += events["penalties_missed"]
                existing.match_history.append(entry)
                existing.current_team_id = team_id
                existing.updated_at = datetime.utcnow()
                await existing.replace(bulk_writer=bw_stats)

        if current_round is not None:
            await apply_disciplinary_suspensions(player_events, player_map, current_round, bulk_writer=bw_players)

        await apply_post_match_fitness(player_events, player_map, match.player_ratings or {}, match.events, bulk_writer=bw_players)


def played_minutes(player_name: str, events) -> int:
    minutes = 90
    for event in events:
        if event.type == "substitution" and event.detail:
            out_name = event.detail.split(";")[0].replace("Saiu: ", "").strip()
            if out_name == player_name:
                return max(0, min(90, event.minute))
            if event.player_name == player_name:
                return max(0, min(90, 90 - event.minute))
    return minutes


def match_stamina_drain(player: Player, minutes: int) -> int:
    if minutes <= 0:
        return 0

    position = getattr(player.position, "value", str(player.position))
    minute_ratio = minutes / 90
    base = 8 + minute_ratio * 14

    if position == "GK":
        base *= 0.12
    elif player.age <= 23:
        base *= 0.55
    elif player.age <= 25:
        base *= 0.72
    elif player.age >= 34:
        base += 5 * minute_ratio
    elif player.age >= 30:
        base += 3 * minute_ratio

    endurance = int(getattr(player.attributes, "stamina", 70) or 70)
    base += max(0, 75 - endurance) / (18 if position == "GK" else 8)

    if minutes <= 70:
        base *= 0.78
    elif minutes >= 90 and player.age >= 30 and position != "GK":
        base *= 1.12

    recovery_factor = max(0.75, min(1.25, float(player.recovery_time or 1.0)))
    drain = round(base / recovery_factor)
    if position == "GK":
        return max(0, min(3, drain))
    if player.age <= 23:
        return max(1, min(12, drain))
    return max(1, drain)


async def apply_post_match_fitness(player_events, player_map, ratings, events, bulk_writer: Optional[BulkWriter] = None):
    for name in player_events.keys():
        player = player_map.get(name)
        if not player:
            continue

        minutes = played_minutes(name, events)
        rating = float(ratings.get(name, 6.0) or 6.0)
        previous_matches = int(player.monthly_matches or 0)
        previous_rating = float(player.monthly_rating or 0.0)
        new_matches = previous_matches + 1

        player.monthly_matches = new_matches
        player.monthly_rating = round(
            ((previous_rating * previous_matches) + rating) / new_matches,
            2,
        )
        player.stamina = max(0, min(100, int(player.stamina or 100) - match_stamina_drain(player, minutes)))
        current_moral = float(getattr(player, "moral", 6.5) or 6.5)
        if minutes >= 75:
            current_moral += 0.15
        elif minutes >= 30:
            current_moral += 0.05
        elif minutes <= 10:
            current_moral -= 0.10
        if rating >= 7:
            current_moral += 0.10
        elif rating < 5.8:
            current_moral -= 0.10
        player.moral = max(1.0, min(10.0, round(current_moral, 2)))
        await player.replace(bulk_writer=bulk_writer)


async def apply_disciplinary_suspensions(player_events, player_map, current_round: int, bulk_writer: Optional[BulkWriter] = None):
    for name, events in player_events.items():
        player = player_map.get(name)
        if not player:
            continue

        if events["red_card"]:
            if events.get("red_card_detail") == "second_yellow":
                player.suspended_until_round = max(player.suspended_until_round, current_round + 1)
                player.suspension_reason = "vermelho"
            else:
                player.suspended_until_round = max(player.suspended_until_round, current_round + 2)
                player.suspension_reason = "vermelho_direto"
            await player.replace(bulk_writer=bulk_writer)
            continue

        yellow_count = int(events.get("yellow_cards", 0) or 0)
        if yellow_count <= 0:
            continue

        player.yellow_cards_season += yellow_count
        if player.yellow_cards_season >= 3:
            player.yellow_cards_season = 0
            player.suspended_until_round = max(player.suspended_until_round, current_round + 1)
            player.suspension_reason = "amarelos"
        await player.replace(bulk_writer=bulk_writer)


class SimulateRequest(BaseModel):
    home_team_id:       str
    away_team_id:       str
    world_id: str = "legacy"
    match_instructions: Optional[MatchInstructions] = None


class InstructionPatch(BaseModel):
    player_id:   str
    instruction: str


class LiveSpeedPatch(BaseModel):
    delay_ms: int


def get_live_session(match_id: str, delay_ms: int = 250) -> dict:
    session = LIVE_MATCH_SESSIONS.setdefault(match_id, {
        "paused": False,
        "stopped": False,
        "delay_ms": delay_ms,
        "last_minute": 0,
    })
    session["stopped"] = False
    if delay_ms:
        session["delay_ms"] = max(50, min(int(delay_ms), 2000))
    return session


async def apply_user_lineup(team: Team, lineup: Optional[dict]) -> Team:
    if not lineup:
        return team

    raw_starters = [str(pid) for pid in lineup.get("starter_ids", []) if pid]
    raw_bench = [str(pid) for pid in lineup.get("bench_ids", []) if pid]
    allowed_ids = set(team.starter_ids + team.bench_ids)

    starters = []
    for pid in raw_starters:
        if pid in allowed_ids and pid not in starters:
            starters.append(pid)

    bench = []
    for pid in raw_bench:
        if pid in allowed_ids and pid not in starters and pid not in bench:
            bench.append(pid)

    for pid in team.starter_ids + team.bench_ids:
        if pid not in starters and pid not in bench:
            bench.append(pid)

    if len(starters) < 11:
        promote = bench[: 11 - len(starters)]
        starters.extend(promote)
        bench = bench[len(promote):]

    team.starter_ids = starters[:11]
    team.bench_ids = bench
    return team


def build_match_replay(match: Match) -> dict:
    events = sorted(match.events or [], key=lambda e: (e.minute or 0, e.event_index or 0, e.type == "full_time"))
    analysis = sorted(match.analysis or [], key=lambda a: a.minute or 0)
    max_event_minute = max([90] + [int(e.minute or 0) for e in events] + [int(a.minute or 0) for a in analysis])
    duration = max(90, min(120, max_event_minute))
    events_by_minute = {minute: [] for minute in range(1, duration + 1)}
    analysis_by_minute = {minute: [] for minute in range(1, duration + 1)}

    for event in events:
        minute = max(1, min(duration, int(event.minute or 1)))
        events_by_minute.setdefault(minute, []).append(event.dict())

    for item in analysis:
        minute = max(1, min(duration, int(item.minute or 1)))
        analysis_by_minute.setdefault(minute, []).append(item.dict())

    stamina_snapshots = {str(k): v for k, v in (match.stamina_snapshots or {}).items()}
    home_score = 0
    away_score = 0
    timeline = []

    for minute in range(1, duration + 1):
        minute_events = events_by_minute.get(minute, [])
        minute_analysis = analysis_by_minute.get(minute, [])

        if not minute_events:
            timeline.append({
                "minute": minute,
                "score": {"home": home_score, "away": away_score},
                "events": [],
                "analysis": minute_analysis,
                "stamina": stamina_snapshots.get(str(minute), {}),
            })
            continue

        for idx, event in enumerate(minute_events):
            if event.get("type") == "goal":
                if event.get("team") == "home":
                    home_score += 1
                elif event.get("team") == "away":
                    away_score += 1

            timeline.append({
                "minute": minute,
                "score": {"home": home_score, "away": away_score},
                "events": [event],
                "analysis": minute_analysis if idx == 0 else [],
                "stamina": stamina_snapshots.get(str(minute), {}) if idx == 0 else {},
            })

    return {
        "match_id": str(match.id),
        "home_team_id": match.home_team_id,
        "away_team_id": match.away_team_id,
        "duration": duration,
        "final_score": match.score.dict(),
        "timeline": timeline,
        "events": [e.dict() for e in events],
        "analysis": [a.dict() for a in analysis],
        "player_ratings": match.player_ratings,
        "stamina_snapshots": stamina_snapshots,
        "pass_stats": match.pass_stats,
        "attendance": match.attendance,
        "ticket_revenue": match.ticket_revenue,
        "played_at": match.played_at,
    }


@router.post("/simulate")
async def simulate(req: SimulateRequest):
    match_instructions = (
        req.match_instructions.model_dump(exclude_none=True)
        if req.match_instructions else {}
    )
    home = await get_in_world(Team, req.home_team_id, req.world_id)
    away = await get_in_world(Team, req.away_team_id, req.world_id)

    if not home:
        raise HTTPException(404, f"Time casa não encontrado: {req.home_team_id}")
    if not away:
        raise HTTPException(404, f"Time visitante não encontrado: {req.away_team_id}")

    from routes.league_route import apply_cpu_lineup_rotation
    user_team = await UserTeam.find_one(UserTeam.world_id == req.world_id)
    user_lineup = match_instructions.get("user_lineup")
    if user_team and user_team.team_id == req.home_team_id:
        home = await apply_user_lineup(home, user_lineup)
    else:
        home = await apply_cpu_lineup_rotation(home)

    if user_team and user_team.team_id == req.away_team_id:
        away = await apply_user_lineup(away, user_lineup)
    else:
        away = await apply_cpu_lineup_rotation(away)

    events, score, analysis, player_ratings, stamina_snapshots, pass_stats, opp_state = await simulate_match(home, away, match_instructions)

    match = Match(
        world_id=req.world_id,
        home_team_id=req.home_team_id,
        away_team_id=req.away_team_id,
        score=MatchResult(home=score["home"], away=score["away"]),
        events=events,
        analysis=analysis,
        player_ratings=player_ratings,
        stamina_snapshots={str(k): v for k, v in stamina_snapshots.items()},
        match_instructions=match_instructions,
        pass_stats=pass_stats,
    )
    await match.insert()
    if opp_state:
        from datetime import datetime
        opp_state.match_id   = str(match.id)
        opp_state.updated_at = datetime.utcnow()
        await opp_state.replace()
    await update_player_stats(match, home, away, pass_stats)

    return {
        "match_id":       str(match.id),
        "score":          score,
        "events":         [e.dict() for e in events],
        "analysis":       [a.dict() for a in analysis],
        "player_ratings": player_ratings,
        "stamina_snapshots": {str(k): v for k, v in stamina_snapshots.items()},
    }


@router.get("/{match_id}/events")
async def get_events(match_id: str, world_id: str = "legacy"):
    match = await get_in_world(Match, match_id, world_id)
    if not match:
        raise HTTPException(404, "Partida não encontrada")
    return {
        "match_id": match_id,
        "score":    match.score.dict(),
        "events":   [e.dict() for e in match.events],
    }


@router.get("/{match_id}/replay")
async def get_replay(match_id: str, world_id: str = "legacy"):
    match = await get_in_world(Match, match_id, world_id)
    if not match:
        raise HTTPException(404, "Partida nÃ£o encontrada")
    return build_match_replay(match)


@router.get("/{match_id}/stream")
async def stream_replay(match_id: str, start_minute: int = 1, delay_ms: int = 250, world_id: str = "legacy"):
    match = await get_in_world(Match, match_id, world_id)
    if not match:
        raise HTTPException(404, "Partida nÃ£o encontrada")

    replay = build_match_replay(match)
    start = max(1, min(int(start_minute or 1), replay["duration"]))
    session = get_live_session(match_id, delay_ms)
    session["last_minute"] = max(0, start - 1)

    async def event_generator():
        yield f"event: metadata\ndata: {json.dumps({k: replay[k] for k in ['match_id', 'home_team_id', 'away_team_id', 'duration', 'final_score']})}\n\n"
        for frame in replay["timeline"]:
            if int(frame["minute"]) < start:
                continue
            while session.get("paused") and not session.get("stopped"):
                yield f"event: heartbeat\ndata: {json.dumps({'match_id': match_id, 'paused': True, 'minute': session.get('last_minute', 0)})}\n\n"
                await asyncio.sleep(1)
            if session.get("stopped"):
                yield f"event: stopped\ndata: {json.dumps({'match_id': match_id, 'minute': session.get('last_minute', 0)})}\n\n"
                return
            session["last_minute"] = int(frame["minute"])
            yield f"event: frame\ndata: {json.dumps(frame)}\n\n"
            delay = max(50, min(int(session.get("delay_ms") or delay_ms or 250), 2000)) / 1000
            await asyncio.sleep(delay)
        yield f"event: finished\ndata: {json.dumps({'match_id': replay['match_id'], 'score': replay['final_score']})}\n\n"
        LIVE_MATCH_SESSIONS.pop(match_id, None)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@router.post("/{match_id}/live/pause")
async def pause_live_match(match_id: str):
    session = get_live_session(match_id)
    session["paused"] = True
    return {"match_id": match_id, "paused": True, "last_minute": session.get("last_minute", 0)}


@router.post("/{match_id}/live/resume")
async def resume_live_match(match_id: str):
    session = get_live_session(match_id)
    session["paused"] = False
    return {"match_id": match_id, "paused": False, "last_minute": session.get("last_minute", 0)}


@router.post("/{match_id}/live/stop")
async def stop_live_match(match_id: str):
    session = get_live_session(match_id)
    session["stopped"] = True
    session["paused"] = False
    return {"match_id": match_id, "stopped": True, "last_minute": session.get("last_minute", 0)}


@router.patch("/{match_id}/live/speed")
async def set_live_match_speed(match_id: str, body: LiveSpeedPatch):
    session = get_live_session(match_id)
    session["delay_ms"] = max(50, min(int(body.delay_ms or 250), 2000))
    return {"match_id": match_id, "delay_ms": session["delay_ms"], "last_minute": session.get("last_minute", 0)}


@router.get("/{match_id}/live/status")
async def get_live_match_status(match_id: str):
    session = get_live_session(match_id)
    return {"match_id": match_id, **session}


@router.get("/{match_id}/log")
async def get_log(match_id: str, world_id: str = "legacy"):
    """Retorna todos os eventos com seus cálculos detalhados."""
    match = await get_in_world(Match, match_id, world_id)
    if not match:
        raise HTTPException(404, "Partida não encontrada")

    log_entries = []
    for e in match.events:
        entry = {
            "minute":      e.minute,
            "type":        e.type,
            "team":        e.team,
            "player_name": e.player_name,
            "zone":        e.zone,
        }
        if e.calculation_log:
            entry["calculation"] = e.calculation_log.dict()
        log_entries.append(entry)

    return {
        "match_id": match_id,
        "score":    match.score.dict(),
        "log":      log_entries,
    }


@router.patch("/{match_id}/instruction")
async def patch_instruction(match_id: str, body: InstructionPatch, world_id: str = "legacy"):
    """Atualiza ou adiciona uma match_instruction para um jogador durante o jogo."""
    match = await get_in_world(Match, match_id, world_id)
    if not match:
        raise HTTPException(404, "Partida não encontrada")

    instructions = match.match_instructions.model_dump(exclude_none=True)
    instructions[body.player_id] = body.instruction
    match.match_instructions = instructions
    await match.replace()

    return {"match_id": match_id, "match_instructions": instructions}
