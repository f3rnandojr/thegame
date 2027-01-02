import asyncio
import time
from datetime import datetime, timedelta

# Quantos dias "Proximo Dia" tenta avancar de uma vez (nunca ultrapassa uma
# partida do proprio clube nem passa por um dia que gere proposta pro clube).
MAX_ADVANCE_DAYS = 2

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from models.game_save import GameSave
from models.game_state import GameState
from models.league import League
from models.match import Match
from models.opponent_state import OpponentState
from models.player import Player, PlayerStatus
from models.player_stats import PlayerStats
from models.standings import Standings
from models.team import Team
from models.transaction import Transaction
from models.training_team import TrainingTeam
from models.user_team import UserTeam
from models.club_finances import ClubFinances
from models.notification import Notification
from models.sponsorship import Sponsorship
from models.transfer_proposal import TransferProposal
from routes.league_route import serialize_league
from routes.finance_route import refresh_team_finance_snapshot, process_monthly_finances
from services.europe_lab_service import EUROPE_COUNTRIES
from services.game_state_service import get_or_create_game_state, reset_game_state
from services.league_service import create_league_with_calendar
from services.transfer_service import TransferService
from services.world_service import (
    create_new_game_world,
    describe_new_game_countries,
    new_game_country_clubs,
)


router = APIRouter(tags=["game"])
new_game_lock = asyncio.Lock()

DEFAULT_COACH_SALARIES = {
    "Goiás": 180000,
    "Goias": 180000,
    "Atlético-GO": 160000,
    "Atletico-GO": 160000,
    "Vila Nova": 120000,
    "Fortaleza": 200000,
}

DIVISION_LABELS = {
    1: "Serie A",
    2: "Serie B",
}

BASE_SPONSORSHIP_CATEGORIES = {"kit_supplier", "master"}
DYNAMIC_SPONSORSHIP_CATEGORIES = {"sleeve", "back", "socks"}

DEFAULT_BASE_SPONSORSHIPS = {
    "Goiás": {
        "kit_supplier": {
            "sponsor_name": "Diadora",
            "value_per_year": 4000000,
            "payment_schedule": "annual",
        },
        "master": {
            "sponsor_name": "Viva Sorte",
            "value_per_year": 8000000,
            "payment_schedule": "monthly",
        },
    },
    "GoiÃ¡s": {
        "kit_supplier": {
            "sponsor_name": "Diadora",
            "value_per_year": 4000000,
            "payment_schedule": "annual",
        },
        "master": {
            "sponsor_name": "Viva Sorte",
            "value_per_year": 8000000,
            "payment_schedule": "monthly",
        },
    },
    "Goias": {
        "kit_supplier": {
            "sponsor_name": "Diadora",
            "value_per_year": 4000000,
            "payment_schedule": "annual",
        },
        "master": {
            "sponsor_name": "Viva Sorte",
            "value_per_year": 8000000,
            "payment_schedule": "monthly",
        },
    },
}

BASE_BRAZIL_TEAM_DIVISIONS = {
    "Red Bull Bragantino": 1,
    "Fluminense": 1,
    "Corinthians": 1,
    "São Paulo": 1,
    "Sao Paulo": 1,
    "Goiás": 2,
    "Goias": 2,
    "Atlético-GO": 2,
    "Atletico-GO": 2,
    "Fortaleza": 2,
    "Vila Nova": 2,
}

BASE_PLAYER_TEAMS = {
    "Goiás": [
        "Tadeu", "Djalma Silva", "Diego Caito", "Luiz Felipe", "Rodrigo",
        "Machado", "Lourenço", "Lucas Lima", "Anselmo Ramon",
        "Nicolas Vichiatto", "Pedrinho", "Luizão", "Baldoria", "Kadu",
        "Brayann", "Luquinhas", "Jean Carlos", "Bruno Sávio", "Cadu", "Gegê",
        "Garcia Cordero Esli Samuel", "Lucas Ribeiro", "Danilo Cunha", "Juninho",
    ],
    "Vila Nova": [
        "Dalberson", "Hayner", "Tiago Pagnussat", "Anderson Jesus", "Willian Formiga",
        "Willian Maranhão", "Marquinhos Gabriel", "André Luís", "Dellatorre",
        "Helton Leite", "Caio Marcelo", "Dodô", "Rafa Silva", "Samuel Xavier", "Renê",
    ],
    "Fortaleza": [
        "Emanuel Brítez", "Lucas Sasha", "Matheus Rossetto", "Lucas Crispim", "Kayke",
    ],
    "Atlético-GO": [
        "Leandro Vilela",
    ],
    "São Paulo": [
        "Rafael", "Arboleda", "Calleri", "Danielzinho", "Ferreirinha", "Díaz Enzo",
        "Gustavo Henrique", "Sabino", "Luan", "Lucas Moura", "Soares Cedric",
        "Tolói Rafael", "Wendell", "Cauly", "Matheus Dória", "Franco Alan",
        "André Silva", "Luciano",
    ],
    "Fluminense": [
        "Ganso", "Fábio", "Otávio", "Renê", "Samuel Xavier", "Serna Kevin",
    ],
    "Red Bull Bragantino": [
        "Fabinho", "Sant'Anna Agustín",
    ],
    "Real Madrid": [
        "Thibaut Courtois", "Dani Carvajal", "Antonio Rudiger", "David Alaba",
        "Ferland Mendy", "Aurelien Tchouameni", "Jude Bellingham", "Federico Valverde",
        "Rodrygo", "Vinicius Junior", "Kylian Mbappe", "Andriy Lunin", "Eder Militao",
        "Eduardo Camavinga", "Arda Guler", "Endrick", "Lucas Vazquez", "Brahim Diaz",
    ],
    "Barcelona": [
        "Joan Garcia", "Jules Kounde", "Ronald Araujo", "Inigo Martinez",
        "Alejandro Balde", "Frenkie de Jong", "Marc Casado", "Pedri", "Lamine Yamal",
        "Raphinha", "Robert Lewandowski", "Marc-Andre ter Stegen", "Pau Cubarsi",
        "Gavi", "Dani Olmo", "Ferran Torres", "Eric Garcia", "Ansu Fati",
    ],
    "Atletico Madrid": [
        "Jan Oblak", "Nahuel Molina", "Robin Le Normand", "David Hancko",
        "Matteo Ruggeri", "Koke", "Marcos Llorente", "Rodrigo De Paul",
        "Giuliano Simeone", "Antoine Griezmann", "Julian Alvarez",
        "Alexander Sorloth", "Alex Baena", "Thiago Almada", "Jose Gimenez",
        "Johnny Cardoso",
    ],
}

BASE_FREE_AGENTS = {
    "Jailson",
    "Victor Sá",
}


async def clear_collection(model):
    await model.get_pymongo_collection().delete_many({})


def default_base_sponsorships_for(team: Team) -> dict:
    configured = DEFAULT_BASE_SPONSORSHIPS.get(team.name)
    if configured:
        return configured

    prestige_factor = max(0.7, min(1.5, (team.prestige or 50) / 60))
    return {
        "kit_supplier": {
            "sponsor_name": "Fornecedor Oficial",
            "value_per_year": round(2500000 * prestige_factor),
            "payment_schedule": "annual",
        },
        "master": {
            "sponsor_name": "Patrocinador Master",
            "value_per_year": round(5000000 * prestige_factor),
            "payment_schedule": "monthly",
        },
    }


async def restore_base_brazil_state():
    teams = await Team.find_all().to_list()
    team_by_name = {team.name: team for team in teams}

    for team in teams:
        if team.name in BASE_BRAZIL_TEAM_DIVISIONS:
            team.country = "Brasil"
            team.division = BASE_BRAZIL_TEAM_DIVISIONS[team.name]
            team.starter_ids = []
            team.bench_ids = []
            await team.replace()

    for team_name, player_names in BASE_PLAYER_TEAMS.items():
        team = team_by_name.get(team_name)
        if not team:
            continue
        for player_name in player_names:
            player = await Player.find_one(Player.name == player_name)
            if not player:
                continue
            player.team_id = str(team.id)
            player.owner_team_id = None
            player.loan_end = None
            player.status = PlayerStatus.CONTRATADO
            if player.contract_end and player.contract_end.year < 2026:
                player.contract_end = datetime(2026, 12, 31)
            await player.replace()

    for player_name in BASE_FREE_AGENTS:
        player = await Player.find_one(Player.name == player_name)
        if not player:
            continue
        player_id = str(player.id)
        for team in team_by_name.values():
            if player_id in (team.starter_ids or []) or player_id in (team.bench_ids or []):
                team.starter_ids = [pid for pid in (team.starter_ids or []) if pid != player_id]
                team.bench_ids = [pid for pid in (team.bench_ids or []) if pid != player_id]
                await team.replace()
        player.team_id = None
        player.owner_team_id = None
        player.loan_end = None
        player.status = PlayerStatus.LIVRE
        await player.replace()

    players = await Player.find_all().to_list()
    players_by_team = {}
    for player in players:
        if player.team_id:
            players_by_team.setdefault(player.team_id, []).append(str(player.id))

    for team in await Team.find_all().to_list():
        if team.name not in BASE_BRAZIL_TEAM_DIVISIONS:
            continue
        roster_ids = players_by_team.get(str(team.id), [])
        team.starter_ids = roster_ids[:11]
        team.bench_ids = roster_ids[11:]
        await team.replace()


async def reset_season_sponsorships():
    await Sponsorship.find({"category": {"$in": list(DYNAMIC_SPONSORSHIP_CATEGORIES)}}).delete()

    season_start = datetime(2026, 1, 1)
    season_end = datetime(2026, 12, 31, 23, 59, 59)
    teams = await Team.find_all().to_list()

    for team in teams:
        base_ids = []
        defaults = default_base_sponsorships_for(team)

        for category, data in defaults.items():
            sponsorship = await Sponsorship.find_one(
                Sponsorship.team_id == str(team.id),
                Sponsorship.category == category,
            )
            if sponsorship:
                sponsorship.sponsor_name = data["sponsor_name"]
                sponsorship.value_per_year = data["value_per_year"]
                sponsorship.payment_schedule = data["payment_schedule"]
                sponsorship.start_date = season_start
                sponsorship.end_date = season_end
                sponsorship.status = "active"
                await sponsorship.replace()
            else:
                sponsorship = Sponsorship(
                    sponsor_id=f"base-{category}-{team.id}",
                    sponsor_name=data["sponsor_name"],
                    team_id=str(team.id),
                    team_name=team.name,
                    category=category,
                    value_per_year=data["value_per_year"],
                    payment_schedule=data["payment_schedule"],
                    start_date=season_start,
                    end_date=season_end,
                    status="active",
                    auto_renew=True,
                )
                await sponsorship.insert()

            base_ids.append(str(sponsorship.id))

        team.finances.sponsorship_ids = base_ids
        await refresh_team_finance_snapshot(team, season_start)


def _game_current_date(state: GameState) -> datetime:
    season_start_date = state.season_anchor()
    preseason_start_date = season_start_date - timedelta(days=max(0, state.preseason_days - 1))
    return preseason_start_date + timedelta(days=max(0, state.current_day - 1))


async def _auto_train_user_team(world_id: str, season: int) -> None:
    """Trains every round the user's team has already played but has no training log for yet
    (catch-up, not just the next pending round), so a round auto-resolved by the CPU scheduler
    never leaves players without rest/recovery or progression."""
    from fastapi import HTTPException as _HTTPException
    from models.training_team import TrainingTeam
    from routes.training_route import process_team_training, TrainingPayload

    user_team = await UserTeam.find_one(UserTeam.world_id == world_id)
    if not user_team:
        return
    league = await League.find_one({"teams": user_team.team_id, "world_id": world_id})
    if not league:
        return

    trained_rounds = {
        log.round for log in await TrainingTeam.find(
            TrainingTeam.team_id == user_team.team_id,
            TrainingTeam.season == season,
            TrainingTeam.world_id == world_id,
        ).to_list()
    }
    played_round_numbers = sorted(
        r.round_number for r in league.rounds
        if any(m.played for m in r.matches) and r.round_number not in trained_rounds
    )
    for round_number in played_round_numbers:
        try:
            await process_team_training(TrainingPayload(
                team_id=user_team.team_id, world_id=world_id,
                current_season=season, current_round=round_number,
            ))
        except _HTTPException:
            pass


async def _auto_simulate_cpu_rounds(world_id: str, leagues: list[League], current_date: datetime, cache=None) -> list[dict]:
    from routes.league_route import (
        due_round_numbers, expire_notifications_for_round, reset_yellow_cards_on_second_turn,
        simulate_league_round_matches,
    )

    user_team = await UserTeam.find_one(UserTeam.world_id == world_id)
    user_team_id = user_team.team_id if user_team else None
    results = []
    # Junta os times de todas as ligas/rodadas processadas neste clique por
    # (round_number+1, world_id) para expirar notificacoes 1 vez por rodada
    # (com todos os times de uma vez) em vez de 1 vez por liga - mesmo
    # resultado (expira as mesmas notificacoes), so sem reler a colecao
    # inteira varias vezes no mesmo clique.
    pending_expire: dict[tuple[int, str], set[str]] = {}
    for league in leagues:
        for due_round in due_round_numbers(league, current_date):
            round_item = next((r for r in league.rounds if r.round_number == due_round), None)
            if not round_item or all(m.played for m in round_item.matches):
                continue
            if not any(m.played for m in round_item.matches):
                await reset_yellow_cards_on_second_turn(due_round, world_id)
            results.extend(await simulate_league_round_matches(
                league, due_round, user_team_id=user_team_id, skip_user_match=True,
                through_date=current_date, cache=cache, expire_notifications=False,
            ))
            key = (due_round + 1, league.world_id)
            pending_expire.setdefault(key, set()).update(league.teams)

    for (round_number, league_world_id), team_ids in pending_expire.items():
        await expire_notifications_for_round(list(team_ids), round_number, league_world_id)

    return results


def resolve_next_calendar_date(state: GameState, leagues: list[League] | None = None) -> datetime | None:
    if not leagues:
        return None

    current_date = _game_current_date(state)
    candidate_dates: list[datetime] = []

    for league in leagues:
        if str(getattr(league, "season", "")) != str(state.current_season):
            continue
        for round_item in getattr(league, "rounds", []) or []:
            for match in getattr(round_item, "matches", []) or []:
                scheduled_date = getattr(match, "scheduled_date", None)
                if not scheduled_date:
                    continue
                if scheduled_date > current_date:
                    candidate_dates.append(scheduled_date)

    if not candidate_dates:
        return None
    return min(candidate_dates)


def _find_pending_user_match(leagues: list[League], user_team_id: str | None, current_date: datetime) -> dict | None:
    """Returns the earliest unplayed match of the user's team whose match day has already
    arrived, so advance-day can refuse to skip past it instead of leaving it stranded."""
    if not user_team_id:
        return None
    candidates = []
    for league in leagues:
        for round_item in league.rounds:
            for match in round_item.matches:
                if match.played:
                    continue
                if user_team_id not in (match.home_team_id, match.away_team_id):
                    continue
                scheduled_date = match.scheduled_date
                if not scheduled_date or scheduled_date.date() > current_date.date():
                    continue
                candidates.append((scheduled_date, league, round_item, match))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    scheduled_date, league, round_item, match = candidates[0]
    return {
        "league_id": str(league.id),
        "league_name": league.name,
        "round_number": round_item.round_number,
        "scheduled_date": scheduled_date.isoformat(),
        "home_team_id": match.home_team_id,
        "away_team_id": match.away_team_id,
    }


def _state_payload(state: GameState, due_proposals=None, next_calendar_date: datetime | None = None, blocked_match: dict | None = None) -> dict:
    season_start_date = state.season_anchor()
    current_date = _game_current_date(state)
    next_match_day = None

    if next_calendar_date is not None:
        next_match_day = max(0, (next_calendar_date - current_date).days)
    elif current_date < season_start_date:
        next_match_day = (season_start_date - current_date).days

    return {
        "status": "BLOCKED" if blocked_match else "SUCCESS",
        "current_season": state.current_season,
        "current_day": state.current_day,
        "current_phase": state.current_phase,
        "preseason_days": state.preseason_days,
        "current_date": current_date.isoformat(),
        "season_start_date": season_start_date.isoformat(),
        "next_match_day": next_match_day,
        "can_play_matches": current_date >= season_start_date,
        "blocked_match": blocked_match,
        "resolved_transfer_proposals": [
            {
                "id": str(proposal.id),
                "player_id": proposal.player_id,
                "from_team_id": proposal.from_team_id,
                "to_team_id": proposal.to_team_id,
                "offer_type": proposal.offer_type,
                "status": proposal.status,
                "resolves_at_day": proposal.resolves_at_day,
            }
            for proposal in (due_proposals or [])
        ],
    }


async def remove_duplicate_leagues():
    leagues = await League.find_all().to_list()
    grouped = {}
    for league in leagues:
        key = (league.country or "", league.division or 0, league.season or "")
        grouped.setdefault(key, []).append(league)

    for group in grouped.values():
        if len(group) <= 1:
            continue

        group.sort(key=lambda item: item.created_at, reverse=True)
        keep = group[0]
        for duplicate in group[1:]:
            await Standings.find(Standings.league_id == str(duplicate.id)).delete()
            await duplicate.delete()

        existing_standings = await Standings.find(Standings.league_id == str(keep.id)).to_list()
        existing_team_ids = {standing.team_id for standing in existing_standings}
        for team_id in keep.teams:
            if team_id not in existing_team_ids:
                team = await Team.get(team_id)
                await Standings(
                    league_id=str(keep.id),
                    season_id=keep.season,
                    team_id=team_id,
                    team_name=team.name if team else team_id,
                ).insert()


async def reset_players_and_teams():
    players = await Player.find_all().to_list()
    season_start = datetime(2026, 1, 1)

    for player in players:
        if player.owner_team_id:
            player.team_id = player.owner_team_id
            player.status = PlayerStatus.CONTRATADO
            player.owner_team_id = None
            player.loan_end = None

        if player.team_id:
            if player.contract_end and player.contract_end <= season_start:
                player.team_id = None
                player.status = PlayerStatus.LIVRE
            else:
                player.status = PlayerStatus.CONTRATADO
        else:
            player.status = PlayerStatus.LIVRE

        player.owner_team_id = None
        player.loan_end = None
        player.signing_bonus_total = 0
        player.signing_bonus_monthly = 0
        player.signing_bonus_months = 0
        player.current_injury = None
        player.is_injured = False
        player.injury_rounds_left = 0
        player.training_regimen = "BALANCED"
        player.stamina = 100
        player.monthly_matches = 0
        player.monthly_rating = 0.0
        player.yellow_cards_season = 0
        player.suspended_until_round = 0
        player.suspension_reason = ""
        player.listed_for_loan = False
        player.listed_for_transfer = False
        await player.replace()

    teams = await Team.find_all().to_list()
    players = await Player.find_all().to_list()
    players_by_id = {str(player.id): player for player in players}
    player_ids_by_team = {}

    for player in players:
        if player.team_id:
            player_ids_by_team.setdefault(player.team_id, []).append(str(player.id))

    for team in teams:
        team_id = str(team.id)
        previous_order = list(dict.fromkeys([*team.starter_ids, *team.bench_ids]))

        valid_previous = [
            player_id
            for player_id in previous_order
            if player_id in players_by_id and players_by_id[player_id].team_id == team_id
        ]
        extras = [
            player_id
            for player_id in player_ids_by_team.get(team_id, [])
            if player_id not in valid_previous
        ]

        ordered_roster = valid_previous + extras
        team.starter_ids = ordered_roster[:11]
        team.bench_ids = ordered_roster[11:]
        team.finances = ClubFinances()
        team.coach_salary = DEFAULT_COACH_SALARIES.get(team.name, team.coach_salary or 100000)
        team.is_in_debt = False
        await team.replace()


def league_name(country: str, division: int, season: str) -> str:
    label = DIVISION_LABELS.get(division, f"Divisao {division}")
    if country == "Brasil":
        return f"Campeonato Brasileiro {label} {season}"
    return f"{country} {label} {season}"


async def build_default_leagues():
    season = "2026"
    countries = ["Brasil"]
    created_leagues = []
    warnings = []

    for country in countries:
        for division in (1, 2):
            teams = await Team.find(Team.country == country, Team.division == division).to_list()
            if len(teams) < 2:
                warnings.append(
                    f"{country} divisao {division} ignorada: precisa de pelo menos 2 times."
                )
                continue

            league = await create_league_with_calendar(
                name=league_name(country, division, season),
                season=season,
                country=country,
                division=division,
                team_ids=[str(team.id) for team in teams],
            )
            league.status = "active"
            await league.replace()
            created_leagues.append(league)

    if not created_leagues:
        teams = await Team.find_all().to_list()
        if len(teams) < 2:
            raise HTTPException(status_code=400, detail="Nao ha times suficientes para iniciar uma liga.")

        fallback_country = teams[0].country or "Brasil"
        fallback_division = teams[0].division or 2
        league = await create_league_with_calendar(
            name=league_name(fallback_country, fallback_division, season),
            season=season,
            country=fallback_country,
            division=fallback_division,
            team_ids=[str(team.id) for team in teams],
        )
        league.status = "active"
        await league.replace()
        created_leagues.append(league)
        warnings.append("Nenhuma divisao brasileira completa encontrada; criada liga fallback.")

    created_leagues.sort(key=lambda item: (item.country or "", item.division or 99))
    return created_leagues, warnings


COUNTRY_FLAG_CODE = {
    "Brasil": "BR", "Espanha": "ES", "Inglaterra": "GB", "Alemanha": "DE",
    "Itália": "IT", "França": "FR", "Rússia": "RU", "Portugal": "PT",
}


def _flag_emoji(country: str) -> str:
    code = COUNTRY_FLAG_CODE.get(country)
    if not code:
        return "🏳️"
    return "".join(chr(0x1F1E6 + ord(letter) - ord("A")) for letter in code)


@router.get("/new-game/options")
async def new_game_options():
    """No DB writes: countries/divisions eligible for a new game (Brasil from the
    file baseline, Europe from the immutable europe_baseline world), plus clubs
    per country, so the frontend can build the Novo Jogo wizard."""
    info = await describe_new_game_countries()
    clubs_by_country = await new_game_country_clubs()
    for entry in info["countries"]:
        entry["flag"] = _flag_emoji(entry["country"])
        entry["clubs"] = clubs_by_country.get(entry["country"], [])
        entry["club_count"] = len(entry["clubs"])
    return info


class NewGameRequest(BaseModel):
    countries: list[str] | None = None
    club_name: str | None = None
    club_country: str | None = None


@router.post("/new-game")
async def new_game(req: NewGameRequest | None = None):
    req = req or NewGameRequest()
    async with new_game_lock:
        try:
            save, leagues = await create_new_game_world(req.countries)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Falha ao clonar o save: {exc}") from exc
        primary_league = next(
            (league for league in leagues if league.country == "Brasil" and league.division == 2),
            leagues[0],
        )

        chosen_team_id = None
        chosen_league_id = None
        if req.club_name:
            query = Team.find(Team.world_id == save.world_id, Team.name == req.club_name)
            if req.club_country:
                query = Team.find(Team.world_id == save.world_id, Team.name == req.club_name, Team.country == req.club_country)
            team = await query.first_or_none()
            if team:
                league = next((item for item in leagues if team.id and str(team.id) in item.teams), None)
                if league:
                    from routes.save_route import select_save_team, SelectSaveTeamRequest
                    await select_save_team(str(save.id), SelectSaveTeamRequest(league_id=str(league.id), team_id=str(team.id)))
                    chosen_team_id = str(team.id)
                    chosen_league_id = str(league.id)

        return {
            "status": "SUCCESS",
            "message": "Novo mundo criado a partir do baseline.",
            "save_id": str(save.id),
            "world_id": save.world_id,
            "league": serialize_league(primary_league),
            "league_id": chosen_league_id or str(primary_league.id),
            "leagues": [serialize_league(league) for league in leagues],
            "user_team_id": chosen_team_id,
            "warnings": [],
            "current_round": 1,
            "current_day": 1,
            "current_phase": "preseason",
            "total_rounds": len(primary_league.rounds),
        }


@router.post("/advance-day")
async def advance_day(user_id: str = "default", world_id: str = "legacy"):
    click_started_at = time.perf_counter()
    timings: dict[str, float] = {}

    def _mark(label: str, started_at: float) -> None:
        timings[label] = timings.get(label, 0.0) + (time.perf_counter() - started_at)

    state = await GameState.find_one(GameState.user_id == user_id, GameState.world_id == world_id)
    if not state:
        state = GameState(user_id=user_id, world_id=world_id)
        await state.insert()
    season = str(state.current_season)
    leagues = await League.find(League.season == season, League.world_id == world_id).to_list()

    user_team_record = await UserTeam.find_one(UserTeam.world_id == world_id)
    user_team_id = user_team_record.team_id if user_team_record else None
    user_team_for_market = await Team.get(user_team_record.team_id) if user_team_record else None

    # Partida do usuario (qualquer competicao: liga, e copa/Champions quando
    # existirem) ja vencida e nao jogada: nao avanca nenhum dia.
    pending_match = _find_pending_user_match(leagues, user_team_id, _game_current_date(state))
    if pending_match:
        next_calendar_date = resolve_next_calendar_date(state, leagues)
        return _state_payload(state, next_calendar_date=next_calendar_date, blocked_match=pending_match)

    from services.contract_rules import notify_user_expiring_contracts
    from services.manager_service import backfill_and_review_coach_tenure

    # Avalia os jogos ja disputados (aproveitamento do treinador atual em
    # qualquer liga) antes de simular a proxima rodada.
    await backfill_and_review_coach_tenure(world_id, season)

    due_proposals: list = []
    stopped_for_match = False
    stopped_for_proposal = False

    # Cache de elenco/tecnicos do clique inteiro: times/jogadores/tecnicos
    # sao carregados em lote na primeira vez que um time aparece numa
    # partida e reaproveitados em todas as rodadas/dias deste clique.
    from services.match_day_cache import MatchDayCache
    cpu_cache = MatchDayCache(world_id)

    for _ in range(MAX_ADVANCE_DAYS):
        state.current_day += 1
        if state.current_phase == "preseason" and _game_current_date(state) >= state.season_anchor():
            state.current_phase = "season"
            await TransferService.seed_initial_loan_list(world_id, user_team_id)
        current_date = _game_current_date(state)

        # Financas mensais so na virada do mes, nunca a cada dia.
        t0 = time.perf_counter()
        month_key = f"{current_date.year}-{current_date.month:02d}"
        if month_key != state.last_finance_month:
            state.last_finance_month = month_key
            await process_monthly_finances(world_id, current_date)
        # Reavaliacao mensal da lista de emprestimos (retira quem entrou no
        # top do elenco ou atingiu uso alto desde a chegada ao clube).
        if month_key != state.last_loan_reeval_month:
            state.last_loan_reeval_month = month_key
            await TransferService.reevaluate_loan_listings(world_id)
        # Reavaliacao mensal da lista de venda (listed_for_transfer) dos
        # clubes CPU - nunca mexe no time do usuario.
        if month_key != state.last_transfer_list_reeval_month:
            state.last_transfer_list_reeval_month = month_key
            await TransferService.reevaluate_transfer_listings(world_id, user_team_id)
        # Evolucao mensal (clubes CPU, emprestados, base promovida) + declinio
        # de veterano em todos os clubes - so na virada do mes, nunca por dia.
        if month_key != state.last_growth_month:
            state.last_growth_month = month_key
            from engine.monthly_growth_engine import process_monthly_growth_cpu_clubs
            await process_monthly_growth_cpu_clubs(world_id)
        # Orcamento de transferencia dos clubes europeus - recalculado 1x por
        # janela (item 4), nunca por dia comum.
        window_id = TransferService._transfer_window_id(current_date, is_europe=True)
        if window_id and window_id != state.last_transfer_window_reset:
            state.last_transfer_window_reset = window_id
            await TransferService.refresh_transfer_window_budgets(world_id, current_date)
        # Folha semanal dos clubes europeus (jogadores+tecnico+staff+base),
        # toda segunda-feira; sul-americanos continuam so no fechamento mensal.
        if current_date.weekday() == 0:
            from services.wage_service import process_weekly_wages
            await process_weekly_wages(world_id, current_date)
        _mark("finance", t0)

        # Jogos de CPU agendados ate esta data sao simulados quando o dia e processado.
        # cpu_cache carrega elencos/tecnicos em lote (so na 1a vez que cada
        # time aparece) e so grava no banco ao final de cada rodada - o
        # mercado, logo a seguir, sempre le o estado ja gravado.
        t0 = time.perf_counter()
        await _auto_simulate_cpu_rounds(world_id, leagues, current_date, cache=cpu_cache)
        _mark("cpu_matches", t0)

        t0 = time.perf_counter()
        await notify_user_expiring_contracts(world_id, current_date)
        # Times/jogadores/PlayerStats do mundo carregados uma vez e
        # reaproveitados pelas N chamadas de mercado (uma por pais) deste
        # dia, em vez de cada uma recarregar tudo de novo.
        from models.player_stats import PlayerStats
        market_world_teams = await Team.find(Team.world_id == world_id).to_list()
        market_world_players = [p for p in await Player.find(Player.world_id == world_id).to_list() if not p.is_retired]
        market_world_stats = {s.player_id: s for s in await PlayerStats.find(PlayerStats.world_id == world_id).to_list()}
        day_proposals = await TransferService.generate_cpu_market_activity(
            state.current_day, world_id=world_id,
            world_teams=market_world_teams, world_players=market_world_players, world_stats=market_world_stats,
        )
        for europe_country in EUROPE_COUNTRIES:
            if user_team_for_market and user_team_for_market.country == europe_country:
                continue  # já coberto pela chamada acima (mercado do próprio time do usuário)
            day_proposals += await TransferService.generate_cpu_market_activity(
                state.current_day, world_id=world_id, country=europe_country,
                world_teams=market_world_teams, world_players=market_world_players, world_stats=market_world_stats,
            )
        due_proposals += await TransferService.resolve_pending_proposals(state.current_day, world_id=world_id)
        due_proposals += await TransferService.resolve_loan_offers(state.current_day, world_id=world_id)
        _mark("market", t0)

        t0 = time.perf_counter()
        await _auto_train_user_team(world_id, state.current_season)
        _mark("training", t0)

        state.updated_at = datetime.utcnow()
        await state.replace()

        # Proposta recebida hoje envolvendo o clube do usuario: para neste dia.
        if user_team_id and any(
            user_team_id in (proposal.from_team_id, proposal.to_team_id) for proposal in day_proposals
        ):
            stopped_for_proposal = True
            break

        # Nunca passar de uma partida do usuario: se ela chegou hoje, para aqui.
        if _find_pending_user_match(leagues, user_team_id, current_date):
            stopped_for_match = True
            break

    print(
        f"[advance-day] {sum(timings.values()):.3f}s total "
        f"(finance={timings.get('finance', 0):.3f}s, cpu_matches={timings.get('cpu_matches', 0):.3f}s, "
        f"market={timings.get('market', 0):.3f}s, training={timings.get('training', 0):.3f}s) "
        f"stopped_for_match={stopped_for_match} stopped_for_proposal={stopped_for_proposal} "
        f"wall={time.perf_counter() - click_started_at:.3f}s"
    )

    next_calendar_date = resolve_next_calendar_date(state, leagues)
    blocked_match = _find_pending_user_match(leagues, user_team_id, _game_current_date(state))
    return _state_payload(state, due_proposals, next_calendar_date, blocked_match=blocked_match)


@router.get("/state")
async def get_game_state(user_id: str = "default", world_id: str = "legacy"):
    state = await GameState.find_one(GameState.user_id == user_id, GameState.world_id == world_id)
    if not state:
        state = GameState(user_id=user_id, world_id=world_id)
        await state.insert()
    season = str(state.current_season)
    leagues = await League.find(League.season == season, League.world_id == world_id).to_list()
    next_calendar_date = resolve_next_calendar_date(state, leagues)

    if state.current_phase == "preseason" and _game_current_date(state) >= state.season_anchor():
        state.current_phase = "season"
        state.updated_at = datetime.utcnow()
        await state.replace()

    return _state_payload(state, next_calendar_date=next_calendar_date)
