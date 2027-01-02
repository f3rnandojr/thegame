from motor.motor_asyncio import AsyncIOMotorClient
from beanie import init_beanie
from dotenv import load_dotenv
import os

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB  = os.getenv("MONGO_DB", "fmengine")

async def init_db():
    from models.player          import Player
    from models.coach           import Coach
    from models.team            import Team
    from models.match           import Match
    from models.user_team       import UserTeam
    from models.player_stats    import PlayerStats
    from models.opponent_state  import OpponentState
    from models.league          import League
    from models.standings       import Standings
    from models.nationality     import Nationality
    from models.sponsor         import Sponsor
    from models.sponsorship     import Sponsorship
    from models.transaction     import Transaction
    from models.stadium         import Stadium
    from models.game_save       import GameSave
    from models.game_state      import GameState
    from models.notification    import Notification
    from models.training_team   import TrainingTeam
    from models.transfer_proposal import TransferProposal
    from models.youth_academy import YouthAcademy
    from models.staff import Staff
    from models.simulation_run import SimulationRun
    from models.coach_history import CoachHistory
    from models.tactics_visual_config import TacticsVisualConfig
    from models.scout import ScoutPreset, ScoutWatchlistEntry

    client = AsyncIOMotorClient(MONGO_URI)
    await init_beanie(
        database=client[MONGO_DB],
        document_models=[Player, Coach, Team, Match, UserTeam, PlayerStats, OpponentState, League, Standings, Nationality, Sponsor, Sponsorship, Transaction, Stadium, GameSave, GameState, Notification, TrainingTeam, TransferProposal, YouthAcademy, Staff, SimulationRun, CoachHistory, TacticsVisualConfig, ScoutPreset, ScoutWatchlistEntry]
    )

    col = PlayerStats.get_pymongo_collection()
    await col.create_index([("position", 1), ("season_stats.tackles_completed", -1)])
    await col.create_index([("season_stats.rating_average", -1)])
    await col.create_index([("season_stats.pass_accuracy", -1)])
    await col.create_index([("world_id", 1), ("player_id", 1)])

    # Indices do Olheiro (filtros combinados sem carregar todos os jogadores).
    player_col = Player.get_pymongo_collection()
    await player_col.create_index([("world_id", 1), ("position", 1), ("overall", -1)])
    await player_col.create_index([("world_id", 1), ("age", 1)])
    await player_col.create_index([("world_id", 1), ("market_value", -1)])
    await player_col.create_index([("world_id", 1), ("team_id", 1)])

    team_col = Team.get_pymongo_collection()
    await team_col.create_index([("world_id", 1), ("country", 1)])

    watchlist_col = ScoutWatchlistEntry.get_pymongo_collection()
    await watchlist_col.create_index([("world_id", 1), ("player_id", 1)], unique=True)
