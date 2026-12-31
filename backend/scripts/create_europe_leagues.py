"""Cria (ou recria) a liga de divisao 1 de cada um dos 5 paises europeus
(Inglaterra, Alemanha, Italia, Espanha, Franca) no mundo informado, com os
10 clubes de maior prestigio ja importados - pre-requisito para o
"Simular Europa (5 ligas + Champions)" do Laboratorio funcionar.

Uso:
    python scripts/create_europe_leagues.py
    python scripts/create_europe_leagues.py --dry-run
    python scripts/create_europe_leagues.py --world-id 6b3453e2b1b095ba194596be --teams-per-league 10
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

from db.connection import init_db
from models.game_state import GameState
from models.league import League
from models.player import Player
from models.standings import Standings
from models.team import Team
from services.europe_lab_service import EUROPE_COUNTRIES
from services.league_service import create_league_with_calendar

DEFAULT_WORLD_ID = "6b3453e2b1b095ba194596be"


async def run(world_id: str, teams_per_league: int, dry_run: bool) -> None:
    load_dotenv()
    await init_db()

    state = await GameState.find_one(GameState.world_id == world_id)
    season = str(state.current_season) if state else "2026"

    for country in EUROPE_COUNTRIES:
        teams = await Team.find(Team.world_id == world_id, Team.country == country).to_list()
        squad_value = {}
        for team in teams:
            players = await Player.find(
                Player.world_id == world_id, Player.team_id == str(team.id),
            ).to_list()
            squad_value[str(team.id)] = sum(p.market_value for p in players)
        teams.sort(key=lambda t: squad_value[str(t.id)], reverse=True)
        chosen = teams[:teams_per_league]

        print(f"\n{country}: {len(teams)} clube(s) importado(s), usando os {len(chosen)} de maior valor de elenco")
        for team in chosen:
            value_m = squad_value[str(team.id)] / 1_000_000
            print(f"  - {team.name} (elenco ~{value_m:.1f}M)")

        if len(chosen) < 2:
            print(f"  !! menos de 2 clubes, pulando {country}")
            continue

        existing = await League.find(
            League.world_id == world_id, League.country == country, League.division == 1,
        ).to_list()

        if dry_run:
            if existing:
                print(f"  (dry-run) substituiria {len(existing)} liga(s) existente(s) de {country}")
            print(f"  (dry-run) criaria liga '{country} Divisao 1 {season}' com {len(chosen)} times")
            continue

        for old_league in existing:
            await Standings.find(Standings.league_id == str(old_league.id)).delete()
            await old_league.delete()

        await create_league_with_calendar(
            name=f"{country} Divisao 1 {season}",
            season=season,
            country=country,
            division=1,
            team_ids=[str(team.id) for team in chosen],
            world_id=world_id,
        )
        print(f"  OK  liga criada com {len(chosen)} times")

    print(f"\nMundo: {world_id} | Modo: {'DRY-RUN (nada gravado)' if dry_run else 'GRAVADO'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--world-id", default=DEFAULT_WORLD_ID)
    parser.add_argument("--teams-per-league", type=int, default=10)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    asyncio.run(run(args.world_id, args.teams_per_league, args.dry_run))
