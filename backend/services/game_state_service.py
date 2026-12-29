from datetime import datetime

from models.game_state import GameState


async def get_or_create_game_state(user_id: str = "default", world_id: str = "legacy") -> GameState:
    state = await GameState.find_one(GameState.user_id == user_id, GameState.world_id == world_id)
    if state:
        return state

    state = GameState(user_id=user_id, world_id=world_id)
    await state.insert()
    return state


async def reset_game_state(user_id: str = "default", season: int = 2026, world_id: str = "legacy") -> GameState:
    existing = await GameState.find_one(GameState.user_id == user_id, GameState.world_id == world_id)
    if existing:
        existing.current_season = season
        existing.current_day = 1
        existing.current_phase = "preseason"
        existing.preseason_days = 10
        existing.updated_at = datetime.utcnow()
        await existing.replace()
        return existing

    state = GameState(user_id=user_id, world_id=world_id, current_season=season, current_day=1)
    await state.insert()
    return state
