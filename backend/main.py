from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from db.connection import init_db
from routes.teams           import router as teams_router, player_router, coach_update_router
from routes.coaches         import router as coaches_router
from routes.match_route     import router as match_router
from routes.user_team       import router as user_team_router
from routes.player_stats    import router as player_stats_router
from routes.opponent_state  import router as opponent_state_router
from routes.league_route    import router as league_router
from routes.finance_route   import router as finance_router
from routes.save_route      import router as save_router
from routes.transfer_route  import router as transfer_router
from routes.scout_route     import router as scout_router
from routes.player_import_route import router as player_import_router
from routes.game_route      import router as game_router
from routes.notifications_route import router as notifications_router
from routes.engine_route    import router as engine_router
from routes.training_route  import router as training_router
from routes.season_route          import router as season_router
from routes.youth_academy_route   import router as youth_academy_router
from routes.lab_route import router as lab_router
from routes.club_import_route import router as club_import_router
from routes.tactics_visual_route import router as tactics_visual_router

app = FastAPI(title="FM Engine API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup():
    await init_db()

@app.get("/")
async def root():
    return {"status": "ok", "message": "FM Engine API rodando"}

app.include_router(teams_router)
app.include_router(coaches_router)
app.include_router(match_router)
app.include_router(user_team_router)
app.include_router(player_stats_router)
app.include_router(opponent_state_router)
app.include_router(league_router, prefix="/league", tags=["league"])
app.include_router(player_router)
app.include_router(coach_update_router)
app.include_router(finance_router, prefix="/finance", tags=["finance"])
app.include_router(save_router, prefix="/save", tags=["save"])
app.include_router(transfer_router, prefix="/transfers", tags=["transfers"])
app.include_router(scout_router)
app.include_router(player_import_router)
app.include_router(game_router, prefix="/game", tags=["game"])
app.include_router(notifications_router, prefix="/notifications", tags=["notifications"])
app.include_router(engine_router, prefix="/engine", tags=["engine"])
app.include_router(training_router, prefix="/training", tags=["training"])
app.include_router(season_router, prefix="/season", tags=["season"])
app.include_router(youth_academy_router)
app.include_router(lab_router)
app.include_router(club_import_router)
app.include_router(tactics_visual_router, prefix="/settings/tactics-visual", tags=["tactics-visual"])
