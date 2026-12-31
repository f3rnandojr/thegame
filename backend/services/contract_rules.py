"""Contract and squad rules applied within a single career world."""

from __future__ import annotations

from datetime import datetime, timedelta
from math import ceil
import random

from models.league import League
from models.notification import Notification
from models.player import Player, PlayerStatus, Position, TacticalRole
from models.player_stats import PlayerStats
from models.team import Team
from models.transfer_proposal import TransferProposal
from services.world_scope import get_in_world


# Contract policy values
CONTRACT_RENEWAL_YEARS = 1
CONTRACT_RENEWAL_REFUSAL_MORAL = 4.0
CONTRACT_LOW_MORAL_WAGE_INCREASE = 0.15
CONTRACT_VETERAN_AGE = 33
CONTRACT_GOOD_RATING = 6.8
CONTRACT_HIGH_POTENTIAL = 80
CONTRACT_YOUTH_MAX_AGE = 23
CONTRACT_YOUTH_BASE_SALARY = 5_000
CONTRACT_YOUTH_TERM_YEARS = 3
CONTRACT_LOW_MINUTES_THRESHOLD = 0.40
CONTRACT_LOAN_PRIORITY_MAX_AGE = 23
CONTRACT_OLD_AGE_THRESHOLD = 36
CONTRACT_FORCED_RETIREMENT_AGE = 40
PLAYER_AGE_INCREMENT_PER_SEASON = 1
RETIRE_SERIE_B_INJURY_CHANCE = 0.75
RETIRE_NO_OFFER_CHANCE = 0.35
CONTRACT_NOTICE_DAYS = 180
MIN_SALE_VALUE = 500_000
FREE_AGENT_LOW_MINUTES_THRESHOLD = 0.40
FREE_AGENT_MINUTES_WEIGHT = 0.35
FREE_AGENT_LOW_MINUTES_WEIGHT = 0.55
FREE_AGENT_SALARY_WEIGHT = 0.35
FREE_AGENT_PRESTIGE_WEIGHT = 0.30
FREE_AGENT_SERIE_B_ATTRACTIVENESS = 10
FREE_AGENT_EXPECTED_MINUTES_BY_RANK = (90, 72, 48, 24, 8)
STANDARD_SEASON_MATCHES = 38
STANDARD_MATCH_MINUTES = 90
MIN_SQUAD_SIZE = 18
MIN_GOALKEEPERS = 2
MORAL_TITLE_BONUS = 0.8
MORAL_PROMOTION_BONUS = 0.6
MORAL_GOAL_BONUS = 0.4
MORAL_RELEGATION_PENALTY = 0.8

# Club-managed sponsorship categories (board signs these automatically each season).
SPONSOR_CATEGORIES = {
    "main": ("Patrocinador Principal", 90_000, 3),
    "kit_supplier": ("Fornecedora de Material Esportivo", 60_000, 3),
    "general": ("Outros Patrocinios / Acordos Gerais", 35_000, 1),
}
SPONSOR_NAME_POOL = {
    "main": ["Banco Itau", "Caixa", "Vivo", "Ambev"],
    "kit_supplier": ["Nike", "Adidas", "Puma", "Umbro"],
    "general": ["PixBet", "Betano", "Unimed", "Havan"],
}

# Tabela de valores anuais (euro) por piso de prestige, por categoria. Config
# editavel: so mexer nos numeros abaixo para reajustar. Usada tanto na
# negociacao inicial quanto na renovacao de patrocinio (mesma tabela).
SPONSOR_VALUE_BY_PRESTIGE_TIER: list[tuple[int, dict[str, int]]] = [
    (90, {"main": 40_000_000, "kit_supplier": 7_000_000, "general": 3_000_000}),
    (80, {"main": 25_000_000, "kit_supplier": 5_000_000, "general": 2_000_000}),
    (70, {"main": 15_000_000, "kit_supplier": 3_000_000, "general": 1_500_000}),
    (60, {"main": 8_000_000, "kit_supplier": 2_000_000, "general": 1_000_000}),
    (45, {"main": 4_000_000, "kit_supplier": 1_000_000, "general": 500_000}),
    (0, {"main": 2_000_000, "kit_supplier": 500_000, "general": 300_000}),
]

# Multiplicador por pais do clube. Resto da Europa cai no default.
SPONSOR_COUNTRY_MULTIPLIER: dict[str, float] = {
    "Inglaterra": 1.2,
    "Brasil": 0.35,
}
SPONSOR_COUNTRY_MULTIPLIER_DEFAULT = 1.0  # resto da Europa (Alemanha, Italia, Espanha, Franca, ...)


def _sponsor_tier_value(prestige: int, category: str) -> int:
    prestige = max(0, min(100, int(prestige or 50)))
    for threshold, values in SPONSOR_VALUE_BY_PRESTIGE_TIER:
        if prestige >= threshold:
            return values[category]
    return SPONSOR_VALUE_BY_PRESTIGE_TIER[-1][1][category]


def _sponsor_country_multiplier(country: str | None) -> float:
    return SPONSOR_COUNTRY_MULTIPLIER.get(country or "", SPONSOR_COUNTRY_MULTIPLIER_DEFAULT)


async def auto_renew_club_sponsorships(world_id: str, next_season: str, team_ids: list[str]) -> list[dict]:
    """Board negotiates sponsorships for every club at season transition; no user approval needed."""
    from models.sponsor import Sponsor
    from models.sponsorship import Sponsorship
    from models.user_team import UserTeam

    year = int(str(next_season)[:4]) if str(next_season)[:4].isdigit() else datetime.utcnow().year
    start_date = datetime(year, 1, 1)
    user_team = await UserTeam.find_one(UserTeam.world_id == world_id)
    user_team_id = str(user_team.team_id) if user_team else None

    signed = []
    for team_id in team_ids:
        team = await get_in_world(Team, team_id, world_id)
        if not team:
            continue

        for category, (label, _base_value, duration_years) in SPONSOR_CATEGORIES.items():
            active = await Sponsorship.find_one(
                Sponsorship.team_id == team_id,
                Sponsorship.category == category,
                Sponsorship.status == "active",
                Sponsorship.world_id == world_id,
            )
            if active and active.end_date >= start_date:
                continue
            sponsor_name = random.choice(SPONSOR_NAME_POOL[category])
            value_per_year = int(round(
                _sponsor_tier_value(team.prestige, category) * _sponsor_country_multiplier(team.country) / 1000
            )) * 1000
            sponsor = await Sponsor.find_one(Sponsor.name == sponsor_name, Sponsor.world_id == world_id)
            if not sponsor:
                sponsor = Sponsor(
                    name=sponsor_name, category=category, country="Brasil",
                    budget_total=10_000_000, prestige=int(team.prestige or 50), world_id=world_id,
                )
                await sponsor.insert()
            end_date = datetime(year + duration_years - 1, 12, 31, 23, 59, 59)
            sponsorship = Sponsorship(
                sponsor_id=str(sponsor.id), sponsor_name=sponsor_name,
                team_id=team_id, team_name=team.name, category=category,
                value_per_year=value_per_year, payment_schedule="monthly",
                start_date=start_date, end_date=end_date, status="active", world_id=world_id,
            )
            await sponsorship.insert()
            if str(sponsorship.id) not in team.finances.sponsorship_ids:
                team.finances.sponsorship_ids.append(str(sponsorship.id))
                await team.replace()

            entry = {
                "team_id": team_id, "team_name": team.name, "category": category,
                "category_label": label, "sponsor_name": sponsor_name,
                "value_per_year": value_per_year, "duration_years": duration_years,
            }
            signed.append(entry)
            if team_id == user_team_id:
                await Notification(
                    world_id=world_id, team_id=team_id,
                    title=f"Novo patrocinio fechado: {label}",
                    content=(
                        f"A diretoria fechou contrato com {sponsor_name} ({label}) "
                        f"no valor de R$ {value_per_year:,.0f}/ano por {duration_years} ano(s)."
                    ).replace(",", "."),
                    type="sponsorship_signed",
                    status="INFO",
                    created_at_round=0,
                    expires_at_round=1_000_000,
                    payload=entry,
                ).insert()
    return signed


def _season_rating(stats: PlayerStats | None, season: int) -> tuple[int, float]:
    entries = [
        entry for entry in (stats.match_history if stats else [])
        if entry.season == season or (entry.season is None and entry.date.year == season)
    ]
    minutes = sum(int(entry.minutes_played or 0) for entry in entries)
    if not entries:
        return 0, 0.0
    rating = (
        sum(float(entry.rating or 0) * int(entry.minutes_played or 0) for entry in entries) / minutes
        if minutes else sum(float(entry.rating or 0) for entry in entries) / len(entries)
    )
    return len(entries), round(rating, 2)


def _season_metrics(stats: PlayerStats | None, season: int, team_matches: int) -> tuple[int, float, float]:
    entries = [
        entry for entry in (stats.match_history if stats else [])
        if entry.season == season or (entry.season is None and entry.date.year == season)
    ]
    matches = len(entries)
    minutes = sum(int(entry.minutes_played or 0) for entry in entries)
    rating = (
        sum(float(entry.rating or 0) * int(entry.minutes_played or 0) for entry in entries) / minutes
        if minutes else sum(float(entry.rating or 0) for entry in entries) / matches if matches else 0.0
    )
    denominator = max(1, team_matches or STANDARD_SEASON_MATCHES) * STANDARD_MATCH_MINUTES
    return matches, round(rating, 2), min(1.0, minutes / denominator)


def should_loan_for_low_minutes(player: Player, stats: PlayerStats | None, season: int, team_matches: int) -> bool:
    if int(player.age or 0) > CONTRACT_LOAN_PRIORITY_MAX_AGE:
        return False
    _, rating, usage = _season_metrics(stats, season, team_matches)
    return rating >= CONTRACT_GOOD_RATING and usage < CONTRACT_LOW_MINUTES_THRESHOLD


async def _team_games_in_season(world_id: str, season: int) -> dict[str, int]:
    leagues = await League.find(League.world_id == world_id, League.season == str(season)).to_list()
    games: dict[str, int] = {}
    for league in leagues:
        for round_item in league.rounds or []:
            for match in round_item.matches or []:
                if not match.played:
                    continue
                games[match.home_team_id] = games.get(match.home_team_id, 0) + 1
                games[match.away_team_id] = games.get(match.away_team_id, 0) + 1
    return games


def free_agent_offer_score(player: Player, team: Team, salary: int, roster: list[Player], stats: PlayerStats | None) -> dict:
    position = str(getattr(player.position, "value", player.position))
    opponents = [
        candidate for candidate in roster
        if str(getattr(candidate.position, "value", candidate.position)) == position
        and not candidate.is_retired
    ]
    opponents.sort(key=lambda candidate: float(candidate.overall or 0), reverse=True)
    rank = sum(float(candidate.overall or 0) >= float(player.overall or 0) for candidate in opponents)
    expected_minutes = FREE_AGENT_EXPECTED_MINUTES_BY_RANK[min(rank, len(FREE_AGENT_EXPECTED_MINUTES_BY_RANK) - 1)]
    _, _, usage = _season_metrics(stats, max((entry.season or entry.date.year for entry in (stats.match_history if stats else [])), default=datetime.utcnow().year), STANDARD_SEASON_MATCHES)
    low_minutes = usage < FREE_AGENT_LOW_MINUTES_THRESHOLD
    minutes_weight = FREE_AGENT_LOW_MINUTES_WEIGHT if low_minutes else FREE_AGENT_MINUTES_WEIGHT
    prestige_weight = FREE_AGENT_PRESTIGE_WEIGHT
    salary_weight = FREE_AGENT_SALARY_WEIGHT
    # Keep configured weights normalized when low playing time shifts importance to the sporting path.
    weight_total = minutes_weight + prestige_weight + salary_weight
    base_salary = max(int(player.salary or 0), int((player.market_value or 0) / 1800), 15_000)
    salary_score = min(100.0, max(0.0, int(salary or 0) / max(1, base_salary) * 50.0))
    prestige_score = min(100.0, max(0.0, float(team.prestige or 0) + (FREE_AGENT_SERIE_B_ATTRACTIVENESS if int(team.division or 0) == 2 else 0)))
    score = (expected_minutes * minutes_weight + salary_score * salary_weight + prestige_score * prestige_weight) / weight_total
    return {
        "score": round(score, 2),
        "expected_minutes": expected_minutes,
        "salary_score": round(salary_score, 2),
        "prestige_score": round(prestige_score, 2),
        "low_minutes_weight": low_minutes,
    }


async def _send_user_contract_notice(team: Team, expiring: list[Player], next_season: str) -> None:
    if not expiring:
        return
    previous = await Notification.find(
        Notification.world_id == team.world_id,
        Notification.team_id == str(team.id),
        Notification.type == "contract_expiry",
    ).to_list()
    if any(str(item.payload.get("next_season")) == str(next_season) for item in previous):
        return

    existing_keys = {
        (str(item.payload.get("player_id")), str(item.payload.get("contract_end")))
        for item in previous
    }
    expiring = [
        player for player in expiring
        if (str(player.id), player.contract_end.isoformat() if player.contract_end else "") not in existing_keys
    ]
    if not expiring:
        return

    rows = [
        {"player_id": str(player.id), "player_name": player.name, "moral": float(player.moral or 6.5)}
        for player in expiring
    ]
    details = ", ".join(f"{row['player_name']} (moral {row['moral']:.1f})" for row in rows)
    await Notification(
        world_id=team.world_id,
        team_id=str(team.id),
        title="Contratos próximos do vencimento",
        content=f"Contratos que vencem antes de {next_season}: {details}. Revise as renovações.",
        type="contract_expiry",
        status="PENDING",
        created_at_round=0,
        expires_at_round=1_000_000,
        payload={"next_season": str(next_season), "contracts": rows},
    ).insert()


async def notify_user_expiring_contracts(world_id: str, current_date: datetime) -> list[dict]:
    from models.user_team import UserTeam

    user_team = await UserTeam.find_one(UserTeam.world_id == world_id)
    team = await get_in_world(Team, user_team.team_id, world_id) if user_team else None
    if not team:
        return []
    end_date = current_date.replace(tzinfo=None) + timedelta(days=CONTRACT_NOTICE_DAYS)
    players = await Player.find(Player.world_id == world_id, Player.team_id == str(team.id)).to_list()
    previous = await Notification.find(
        Notification.world_id == world_id,
        Notification.team_id == str(team.id),
        Notification.type == "contract_expiry",
    ).to_list()
    sent = {
        (str(item.payload.get("player_id")), str(item.payload.get("contract_end")))
        for item in previous
    }
    notified = []
    for player in players:
        contract_end = player.contract_end.replace(tzinfo=None) if player.contract_end and player.contract_end.tzinfo else player.contract_end
        if not contract_end or player.is_retired or not current_date.replace(tzinfo=None) < contract_end <= end_date:
            continue
        key = (str(player.id), contract_end.isoformat())
        if key in sent:
            continue
        moral = float(player.moral or 6.5)
        await Notification(
            world_id=world_id,
            team_id=str(team.id),
            title=f"Contrato de {player.name} próximo do vencimento",
            content=f"Vence em {contract_end.date().isoformat()}. Moral: {moral:.1f}. Você decide se deseja renovar.",
            type="contract_expiry",
            status="PENDING",
            created_at_round=0,
            expires_at_round=1_000_000,
            payload={"player_id": str(player.id), "player_name": player.name, "contract_end": contract_end.isoformat(), "moral": moral},
        ).insert()
        notified.append({"player_id": str(player.id), "player_name": player.name, "moral": moral})
    return notified


async def evaluate_expiring_contracts(world_id: str, next_season: str, user_team_id: str | None) -> dict:
    season_start = datetime(int(str(next_season)[:4]), 1, 1)
    current_year = season_start.year - 1
    players = await Player.find(Player.world_id == world_id).to_list()
    expiring_by_team: dict[str, list[Player]] = {}
    for player in players:
        if player.team_id and player.contract_end and player.contract_end < season_start:
            expiring_by_team.setdefault(str(player.team_id), []).append(player)

    decisions = {"renewed": [], "released": [], "refused": []}
    if user_team_id:
        user_team = await get_in_world(Team, user_team_id, world_id)
        if user_team:
            await _send_user_contract_notice(user_team, expiring_by_team.get(str(user_team.id), []), next_season)

    teams = await Team.find(Team.world_id == world_id).to_list()
    all_stats = await PlayerStats.find(PlayerStats.world_id == world_id).to_list()
    stats_by_player = {str(doc.player_id): doc for doc in all_stats if doc.player_id}
    games_by_team = await _team_games_in_season(world_id, current_year)
    for team in teams:
        team_id = str(team.id)
        if team_id == str(user_team_id or ""):
            continue
        due = expiring_by_team.get(team_id, [])
        if not due:
            continue
        player_data = {}
        for player in due:
            matches, rating, minutes_ratio = _season_metrics(
                stats_by_player.get(str(player.id)), current_year, games_by_team.get(team_id, 0)
            )
            starter = str(player.id) in (team.starter_ids or [])
            youth_priority = int(player.age or 0) <= CONTRACT_YOUTH_MAX_AGE and int(player.potential or 0) >= CONTRACT_HIGH_POTENTIAL
            good_low_minutes_youth = (
                rating >= CONTRACT_GOOD_RATING
                and minutes_ratio < CONTRACT_LOW_MINUTES_THRESHOLD
                and int(player.age or 0) <= CONTRACT_LOAN_PRIORITY_MAX_AGE
            )
            eligible = starter or rating >= CONTRACT_GOOD_RATING or youth_priority
            player_data[str(player.id)] = (matches, rating, starter, youth_priority, eligible, minutes_ratio, good_low_minutes_youth)

        # Age, playing time, form, and high-potential youth determine who gets the budget first.
        due.sort(key=lambda player: (
            player_data[str(player.id)][6],
            player_data[str(player.id)][3],
            player_data[str(player.id)][2],
            player_data[str(player.id)][1],
            player_data[str(player.id)][0],
        ), reverse=True)
        team_roster = await Player.find(Player.team_id == team_id, Player.world_id == world_id).to_list()
        current_wages = sum(max(0, int(player.salary or 0)) for player in team_roster)
        wage_budget = max(0, int(team.finances.wage_budget or 0))

        for player in due:
            matches, rating, starter, youth_priority, eligible, minutes_ratio, good_low_minutes_youth = player_data[str(player.id)]
            current_salary = max(0, int(player.salary or 0))
            base_salary = max(current_salary, int((player.market_value or 0) / 1800), 15_000)
            offered_salary = base_salary
            if 5.0 <= float(player.moral or 6.5) <= 6.0:
                offered_salary = ceil(base_salary * (1 + CONTRACT_LOW_MORAL_WAGE_INCREASE))
            reason = ""
            if int(player.age or 0) >= CONTRACT_FORCED_RETIREMENT_AGE:
                decisions["released"].append({"team_id": team_id, "player_id": str(player.id), "player_name": player.name, "reason": "aposentadoria obrigatória aos 40"})
                continue
            if float(player.moral or 6.5) <= CONTRACT_RENEWAL_REFUSAL_MORAL:
                reason = "recusou por moral baixa"
                decisions["refused"].append({"team_id": team_id, "player_id": str(player.id), "player_name": player.name, "reason": reason, "moral": player.moral})
                continue
            if good_low_minutes_youth:
                eligible = True
            elif minutes_ratio < CONTRACT_LOW_MINUTES_THRESHOLD and int(player.age or 0) >= CONTRACT_VETERAN_AGE:
                reason = "veterano com pouca minutagem"
            elif minutes_ratio < CONTRACT_LOW_MINUTES_THRESHOLD and rating >= CONTRACT_GOOD_RATING:
                reason = "boa nota, mas baixa minutagem e sem vaga regular"
            elif not eligible:
                reason = "pouca participação e desempenho abaixo do critério"
            elif current_wages - current_salary + offered_salary > wage_budget:
                reason = "orçamento salarial insuficiente"
                decisions["refused"].append({"team_id": team_id, "player_id": str(player.id), "player_name": player.name, "reason": reason, "moral": player.moral})
                continue
            else:
                player.salary = offered_salary
                player.contract_end = datetime(int(str(next_season)[:4]) + CONTRACT_RENEWAL_YEARS - 1, 12, 31)
                player.listed_for_loan = good_low_minutes_youth
                await player.replace()
                current_wages = current_wages - current_salary + offered_salary
                reason = "boa nota e baixa minutagem; renovado para buscar empréstimo" if good_low_minutes_youth else "jovem com alto potencial" if youth_priority else "titular" if starter else f"boa nota ({rating:.2f})"
                if 5.0 <= float(player.moral or 6.5) <= 6.0:
                    reason += "; moral 5–6 exigiu +15%"
                decisions["renewed"].append({"team_id": team_id, "player_id": str(player.id), "player_name": player.name, "reason": reason, "salary": offered_salary})
                continue

            listed = float(player.market_value or 0) >= MIN_SALE_VALUE
            if listed:
                player.listed_for_transfer = True
                await player.replace()
            decisions["released"].append({
                "team_id": team_id, "player_id": str(player.id), "player_name": player.name,
                "reason": reason, "listed_for_transfer": listed, "market_value": player.market_value,
            })

    return decisions


async def apply_season_retirement_rules(
    world_id: str,
    season: int,
    next_season: str,
    divisions_by_team: dict[str, int | None],
    user_team_id: str | None = None,
) -> dict:
    players = [
        player for player in await Player.find(Player.world_id == world_id).to_list()
        if not player.is_retired
    ]
    stats_docs = await PlayerStats.find(PlayerStats.world_id == world_id).to_list()
    stats_by_player = {str(doc.player_id): doc for doc in stats_docs if doc.player_id}
    games_by_team = await _team_games_in_season(world_id, season)
    player_ids = [str(player.id) for player in players if int(player.age or 0) >= CONTRACT_OLD_AGE_THRESHOLD]
    offers = await TransferProposal.find({
        "world_id": world_id,
        "player_id": {"$in": player_ids},
        "offer_type": {"$in": ["free_agent", "buy", "loan"]},
        "status": {"$nin": ["refused", "rejected"]},
    }).to_list() if player_ids else []
    offers_by_player: dict[str, list[TransferProposal]] = {}
    for offer in offers:
        offer_season = (offer.offer_details or {}).get("season")
        if offer_season is None and offer.created_at:
            offer_season = offer.created_at.year
        if str(offer_season) == str(season):
            offers_by_player.setdefault(str(offer.player_id), []).append(offer)

    result = {"retired": [], "seeking_serie_b": [], "vacated_team_ids": []}
    for player in players:
        age = int(player.age or 0)
        team_id = str(player.team_id) if player.team_id else None
        division = divisions_by_team.get(team_id) if team_id else None
        if division is None and team_id:
            team = await get_in_world(Team, team_id, world_id)
            division = team.division if team else None
        _, _, minutes_ratio = _season_metrics(
            stats_by_player.get(str(player.id)), season, games_by_team.get(team_id or "", 0)
        )
        low_minutes = minutes_ratio < CONTRACT_LOW_MINUTES_THRESHOLD
        reason = None

        if age >= CONTRACT_FORCED_RETIREMENT_AGE:
            reason = "40 anos: aposentadoria ao fim da temporada"
        elif age >= CONTRACT_OLD_AGE_THRESHOLD and int(division or 0) == 2 and low_minutes and int(player.injuries_this_season or 0) >= 2:
            if random.random() < RETIRE_SERIE_B_INJURY_CHANCE:
                reason = "36+ na Série B, baixa minutagem e 2+ lesões"
        elif age >= CONTRACT_OLD_AGE_THRESHOLD and int(division or 0) == 1 and low_minutes:
            if team_id and team_id != user_team_id and not player.listed_for_transfer:
                player.listed_for_transfer = True
                await player.replace()
                result.setdefault("listed_for_transfer", []).append({
                    "player_id": str(player.id), "player_name": player.name,
                    "team_id": team_id, "market_value": player.market_value,
                    "reason": "36+ na Série A com baixa minutagem; listado para transferência (segue no elenco)",
                })

        contract_expiring = bool(player.contract_end and player.contract_end < datetime(int(str(next_season)[:4]), 1, 1))
        available_without_offer = player.team_id is None or contract_expiring
        if not reason and age >= CONTRACT_OLD_AGE_THRESHOLD and available_without_offer and not offers_by_player.get(str(player.id)):
            if random.random() < RETIRE_NO_OFFER_CHANCE:
                reason = "36+ sem proposta de clube"

        if reason:
            old_team_id = str(player.team_id) if player.team_id else team_id
            if player.team_id:
                team = await get_in_world(Team, player.team_id, world_id)
                if team:
                    team.starter_ids = [pid for pid in (team.starter_ids or []) if pid != str(player.id)]
                    team.bench_ids = [pid for pid in (team.bench_ids or []) if pid != str(player.id)]
                    await team.replace()
            player.team_id = None
            player.owner_team_id = None
            player.loan_end = None
            player.status = PlayerStatus.LIVRE
            player.is_retired = True
            player.retired_at_season = season
            player.market_status = "retired"
            player.listed_for_transfer = False
            player.listed_for_loan = False
            await player.replace()
            result["retired"].append({
                "player_id": str(player.id), "player_name": player.name,
                "from_team_id": old_team_id, "reason": reason,
            })
            if old_team_id:
                result["vacated_team_ids"].append(old_team_id)

    # Injury totals are season-scoped and cleared only after retirement decisions are made.
    all_players = await Player.find(Player.world_id == world_id).to_list()
    for player in all_players:
        if not player.is_retired:
            player.age = int(player.age or 0) + PLAYER_AGE_INCREMENT_PER_SEASON
        if int(player.injuries_this_season or 0) or not player.is_retired:
            player.injuries_this_season = 0
            await player.replace()
    result["vacated_team_ids"] = sorted(set(result["vacated_team_ids"]))
    return result


async def _make_youth_player(team: Team, position: Position) -> Player:
    is_keeper = position == Position.GK
    roster = await Player.find(Player.team_id == str(team.id), Player.world_id == team.world_id).to_list()
    average_overall = sum(float(player.overall or 0) for player in roster) / len(roster) if roster else 50
    overall = max(45, min(60, int(average_overall)))
    attributes = {
        "pace": 48, "passing": 48, "dribbling": 45, "shooting": 40,
        "defending": 48, "tackling": 48, "aerial": 50, "physical": 50,
        "stamina": 55, "composure": 48, "positioning": 50,
        "reflexes": 55 if is_keeper else None,
        "handling": 55 if is_keeper else None,
        "distribution": 50 if is_keeper else None,
    }
    from models.player import PlayerAttributes
    player = Player(
        world_id=team.world_id,
        name=f"Jovem da base {team.name} {position.value} {len(roster) + 1}",
        age=18,
        nationality="Brasil",
        nationality_code="BR",
        position=position,
        tactical_role=TacticalRole.TRADITIONAL_KEEPER if is_keeper else None,
        team_id=str(team.id),
        attributes=PlayerAttributes(**attributes),
        overall=float(overall),
        potential=min(75, overall + 15),
        salary=CONTRACT_YOUTH_BASE_SALARY,
        contract_end=datetime(datetime.utcnow().year + CONTRACT_YOUTH_TERM_YEARS, 12, 31),
        status=PlayerStatus.CONTRATADO,
        moral=6.5,
        stamina=100,
    )
    await player.insert()
    return player


async def ensure_minimum_squads(
    world_id: str,
    next_season: str,
    academy_only_team_ids: set[str] | None = None,
) -> list[dict]:
    contract_end = datetime(int(str(next_season)[:4]) + CONTRACT_YOUTH_TERM_YEARS - 1, 12, 31)
    teams = await Team.find(Team.world_id == world_id).to_list()
    free_players = await Player.find(Player.world_id == world_id, Player.status == PlayerStatus.LIVRE, Player.team_id == None).to_list()
    results = []
    for team in teams:
        roster = await Player.find(Player.world_id == world_id, Player.team_id == str(team.id)).to_list()
        keepers = [player for player in roster if player.position == Position.GK]
        added = []
        while len(roster) < MIN_SQUAD_SIZE or len(keepers) < MIN_GOALKEEPERS:
            need_keeper = len(keepers) < MIN_GOALKEEPERS
            candidates = [] if str(team.id) in (academy_only_team_ids or set()) else [
                player for player in free_players if not need_keeper or player.position == Position.GK
            ]
            candidates.sort(key=lambda player: (player.position == Position.GK, int(player.potential or 0), float(player.overall or 0)), reverse=True)
            if candidates:
                player = candidates.pop(0)
                free_players.remove(player)
                source = "free_agent"
                player.team_id = str(team.id)
                player.status = PlayerStatus.CONTRATADO
                player.contract_end = contract_end
                player.salary = max(CONTRACT_YOUTH_BASE_SALARY, int(player.salary or 0))
                await player.replace()
            else:
                player = await _make_youth_player(team, Position.GK if need_keeper else Position.CM)
                source = "academy"
            pid = str(player.id)
            if pid not in (team.starter_ids or []) and pid not in (team.bench_ids or []):
                team.bench_ids.append(pid)
            roster.append(player)
            if player.position == Position.GK:
                keepers.append(player)
            added.append({"player_id": pid, "player_name": player.name, "source": source})
        await team.replace()
        results.append({"team_id": str(team.id), "team_name": team.name, "roster_size": len(roster), "goalkeepers": len(keepers), "added": added})
    return results


async def apply_player_morale_outcome(world_id: str, team_id: str, title: bool, promoted: bool, relegated: bool, goal_met: bool) -> dict:
    if relegated:
        delta, reason = -MORAL_RELEGATION_PENALTY, "rebaixamento"
    elif title:
        delta, reason = MORAL_TITLE_BONUS, "título"
    elif promoted:
        delta, reason = MORAL_PROMOTION_BONUS, "acesso"
    elif goal_met:
        delta, reason = MORAL_GOAL_BONUS, "meta cumprida"
    else:
        return {"team_id": team_id, "reason": "sem alteração", "players_changed": 0}

    players = await Player.find(Player.world_id == world_id, Player.team_id == team_id).to_list()
    for player in players:
        player.moral = max(1.0, min(10.0, round(float(player.moral or 6.5) + delta, 1)))
        await player.replace()
    return {"team_id": team_id, "reason": reason, "delta": delta, "players_changed": len(players)}
