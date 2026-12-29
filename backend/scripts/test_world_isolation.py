"""Integration check: save mutations do not escape their world."""

from __future__ import annotations

import asyncio
import sys

from bson import json_util

from db.connection import init_db
from models.coach import Coach
from models.coach_history import CoachHistory
from models.game_save import GameSave
from models.game_state import GameState
from models.league import League
from models.match import Match
from models.notification import Notification
from models.opponent_state import OpponentState
from models.player import Player
from models.player_stats import PlayerStats
from models.sponsorship import Sponsorship
from models.stadium import Stadium
from models.standings import Standings
from models.staff import Staff
from models.team import Team
from models.training_team import TrainingTeam
from models.transaction import Transaction
from models.transfer_proposal import TransferProposal
from models.user_team import UserTeam
from models.youth_academy import YouthAcademy
from models.sponsor import Sponsor
from routes.finance_route import CreateSponsorshipRequest, TransferRequest, create_sponsorship, process_transfer
from routes.match_route import SimulateRequest, simulate
from routes.save_route import AcceptManagerOfferRequest, SelectSaveTeamRequest, accept_manager_offer, select_save_team
from services.manager_service import review_match
from services.world_scope import get_in_world
from routes.season_route import SeasonTransitionRequest, transition_season
from services.world_service import create_world_from_baseline


WORLD_MODELS = (
    GameSave, GameState, League, Match, Notification, OpponentState, Player,
    PlayerStats, Sponsorship, Stadium, Standings, Staff, Team, TrainingTeam,
    Transaction, TransferProposal, UserTeam, YouthAcademy, Coach, CoachHistory,
)


async def signature(model, world_id: str) -> str:
    rows = await model.get_pymongo_collection().find({"world_id": world_id}).sort("_id", 1).to_list(length=None)
    return json_util.dumps(rows, sort_keys=True)


async def main() -> None:
    await init_db()
    baseline_before = {model: await signature(model, "baseline") for model in WORLD_MODELS}
    worlds: list[str] = []
    try:
        save_a, leagues_a = await create_world_from_baseline()
        worlds.append(save_a.world_id)
        save_b, _ = await create_world_from_baseline()
        worlds.append(save_b.world_id)
        if save_a.world_id == save_b.world_id:
            raise AssertionError("Os saves receberam o mesmo world_id")

        b_before = {model: await signature(model, save_b.world_id) for model in WORLD_MODELS}
        league_a = next(league for league in leagues_a if league.country == "Brasil" and league.division == 2)
        match = league_a.rounds[0].matches[0]
        await simulate(SimulateRequest(
            home_team_id=match.home_team_id,
            away_team_id=match.away_team_id,
            world_id=save_a.world_id,
        ))
        if b_before != {model: await signature(model, save_b.world_id) for model in WORLD_MODELS}:
            raise AssertionError("A partida alterou documentos do save B")
        if baseline_before != {model: await signature(model, "baseline") for model in WORLD_MODELS}:
            raise AssertionError("A partida alterou o baseline")

        teams_a = await Team.find(Team.world_id == save_a.world_id).to_list()
        teams_a.sort(key=lambda item: (-(item.prestige or 0), str(item.id)))
        buyer = teams_a[0]
        seller = next(team for team in teams_a if str(team.id) != str(buyer.id))
        players_a = await Player.find(Player.world_id == save_a.world_id, Player.team_id == str(seller.id)).sort("overall").to_list()
        player = next((item for item in players_a if item.overall < 62), players_a[0])
        buyer.finances.balance = max(buyer.finances.balance, 1_000_000_000)
        buyer.finances.transfer_budget = max(buyer.finances.transfer_budget, 1_000_000_000)
        await buyer.replace()
        await process_transfer(TransferRequest(
            world_id=save_a.world_id,
            from_team_id=str(seller.id),
            to_team_id=str(buyer.id),
            player_id=str(player.id),
            amount=1,
        ))
        if b_before != {model: await signature(model, save_b.world_id) for model in WORLD_MODELS}:
            raise AssertionError("A transferência alterou documentos do save B")
        if baseline_before != {model: await signature(model, "baseline") for model in WORLD_MODELS}:
            raise AssertionError("A transferência alterou o baseline")

        sponsor = await Sponsor.find_one(Sponsor.active == True)
        if sponsor:
            from datetime import datetime, timedelta
            now = datetime.utcnow()
            await create_sponsorship(CreateSponsorshipRequest(
                world_id=save_a.world_id,
                sponsor_id=str(sponsor.id),
                team_id=str(buyer.id),
                value_per_year=1000,
                start_date=now,
                end_date=now + timedelta(days=365),
            ))
            if b_before != {model: await signature(model, save_b.world_id) for model in WORLD_MODELS}:
                raise AssertionError("O patrocínio alterou documentos do save B")
            if baseline_before != {model: await signature(model, "baseline") for model in WORLD_MODELS}:
                raise AssertionError("O patrocínio alterou o baseline")

        managed_team_id = league_a.teams[0]
        managed_team = await get_in_world(Team, managed_team_id, save_a.world_id)
        await select_save_team(str(save_a.id), SelectSaveTeamRequest(league_id=str(league_a.id), team_id=managed_team_id))
        old_coach_id = managed_team.coach_id
        managed_team.board_confidence = 1
        managed_team.fan_confidence = 20
        managed_team.coach_grace_games_left = 3
        await managed_team.replace()
        active_save = await GameSave.get(save_a.id)
        active_coach = await get_in_world(Coach, managed_team.coach_id, save_a.world_id)
        if not active_save.manager_employed or not active_coach or not active_coach.is_user_manager:
            raise AssertionError("O treinador do save não foi registrado corretamente")
        rival_id = next(team_id for team_id in league_a.teams if team_id != managed_team_id)
        for round_number in range(1, 4):
            await review_match(save_a.world_id, managed_team_id, rival_id, 0, 4, str(league_a.id), round_number, league_a.season)
            interim_save = await GameSave.get(save_a.id)
            managed_team = await get_in_world(Team, managed_team_id, save_a.world_id)
            if not interim_save.manager_employed or managed_team.coach_id != old_coach_id:
                raise AssertionError("A tolerância inicial não protegeu as três partidas")
        await review_match(save_a.world_id, managed_team_id, rival_id, 0, 4, str(league_a.id), 4, league_a.season)
        refreshed_save = await GameSave.get(save_a.id)
        managed_team = await get_in_world(Team, managed_team_id, save_a.world_id)
        if refreshed_save.manager_employed or not refreshed_save.manager_offers:
            raise AssertionError(f"A demissão não concluiu: empregado={refreshed_save.manager_employed}, ofertas={refreshed_save.manager_offers}, confiança={managed_team.board_confidence}, treinador={managed_team.coach_id}")
        if managed_team.coach_id == old_coach_id or managed_team.coach_grace_games_left != 3:
            raise AssertionError("O clube não contratou outro treinador com tolerância de três jogos")
        await accept_manager_offer(str(save_a.id), AcceptManagerOfferRequest(team_id=refreshed_save.manager_offers[0]["team_id"]))
        rehired_save = await GameSave.get(save_a.id)
        rehired_coach = await get_in_world(Coach, rehired_save.manager_coach_id, save_a.world_id)
        if not rehired_save.manager_employed or not rehired_coach or not rehired_coach.is_user_manager:
            raise AssertionError("O usuário não conseguiu aceitar uma proposta")
        rehired_team = await get_in_world(Team, rehired_save.manager_team_id, save_a.world_id)
        rehired_league = next(item for item in leagues_a if str(rehired_team.id) in item.teams)
        rival_id = next(team_id for team_id in rehired_league.teams if team_id != str(rehired_team.id))
        rehired_team.board_confidence = 29
        rehired_team.fan_confidence = 10
        rehired_team.coach_grace_games_left = 0
        rehired_team.ultimatum_games_left = None
        await rehired_team.replace()
        await review_match(save_a.world_id, str(rehired_team.id), rival_id, 0, 4, str(rehired_league.id), 5, rehired_league.season)
        rehired_team = await get_in_world(Team, str(rehired_team.id), save_a.world_id)
        if rehired_team.ultimatum_games_left != 2:
            raise AssertionError("A diretoria não deu ultimato de duas partidas")
        await review_match(save_a.world_id, str(rehired_team.id), rival_id, 0, 4, str(rehired_league.id), 6, rehired_league.season)
        rehired_team = await get_in_world(Team, str(rehired_team.id), save_a.world_id)
        if rehired_team.ultimatum_games_left != 1:
            raise AssertionError("O ultimato não contou a segunda partida")
        await review_match(save_a.world_id, str(rehired_team.id), rival_id, 0, 4, str(rehired_league.id), 7, rehired_league.season)
        if (await GameSave.get(save_a.id)).manager_employed:
            raise AssertionError("A diretoria não demitiu após o ultimato")
        if b_before != {model: await signature(model, save_b.world_id) for model in WORLD_MODELS}:
            raise AssertionError("A troca de treinador alterou documentos do save B")
        if baseline_before != {model: await signature(model, "baseline") for model in WORLD_MODELS}:
            raise AssertionError("A troca de treinador alterou o baseline")

        for league in leagues_a:
            league.rounds = [round_item.model_copy(update={"status": "played"}) for round_item in league.rounds]
            league.status = "finished"
            await league.replace()
            rows = await Standings.find(Standings.league_id == str(league.id), Standings.world_id == save_a.world_id).to_list()
            ordered = sorted(rows, key=lambda row: str(row.team_id))
            for index, row in enumerate(ordered):
                row.position = index + 1
                row.played = 38
                row.points = max(0, 3 * (len(ordered) - index - 1))
                await row.replace()

        source = next((league for league in leagues_a if league.country == "Brasil" and league.division == 2), None)
        if source is None:
            raise AssertionError("O baseline nao tem liga brasileira de segunda divisao")

        b_before = {model: await signature(model, save_b.world_id) for model in WORLD_MODELS}
        await transition_season(SeasonTransitionRequest(
            league_id=str(source.id), next_season="2027", relegation_slots=2, world_id=save_a.world_id,
        ))
        b_after = {model: await signature(model, save_b.world_id) for model in WORLD_MODELS}
        baseline_after = {model: await signature(model, "baseline") for model in WORLD_MODELS}
        if b_before != b_after:
            raise AssertionError("A transicao alterou documentos do save B")
        if baseline_before != baseline_after:
            raise AssertionError("A transicao alterou documentos baseline")
        print("OK: isolamento, tolerância de 3 jogos, ultimato, demissão e retorno do treinador.")
    finally:
        if worlds:
            for model in WORLD_MODELS:
                await model.get_pymongo_collection().delete_many({"world_id": {"$in": worlds}})


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())
