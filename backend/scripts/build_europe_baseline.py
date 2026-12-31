"""Reconstroi do zero o mundo-fonte europeu (world_id='europe_baseline'):
Inglaterra, Alemanha, Italia, Espanha e Franca, com os mesmos clubes ja
escolhidos hoje no save do Liverpool, mas recalculados com as novas regras
financeiras (saldo = 10% do elenco, folha = folha real x 1,15).

So cria Team/Player/Coach/Stadium (via insert cru no pymongo, sem passar pelo
before_event do Beanie) -- nenhuma liga, patrocinio, TV ou fechamento mensal.
Esse mundo e' protegido (models/world_document.py) e nunca deve ser jogado:
e' clonado por create_new_game_world() toda vez que alguem cria um save novo
com paises europeus.

Uso: python -m scripts.build_europe_baseline
"""
import asyncio
import sys

from bson import ObjectId

from db.connection import init_db
from models.club_finances import ClubFinances
from models.coach import Coach, Formation, PlayStyle
from models.player import Player, PlayerAttributes
from models.stadium import SectionPrices, Stadium, StadiumSections
from models.team import Team, TransferProfile
from services import club_import_service as svc
from services.prestige_service import recalculate_world_prestige

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

WORLD_ID = "europe_baseline"
EUROPE_COUNTRIES = ["Inglaterra", "Alemanha", "Itália", "Espanha", "França"]

# Mesmos clubes ja escolhidos no save do Liverpool hoje, por pais (external_id
# do dataset Transfermarkt) -- reaproveitado so para decidir QUAIS clubes
# entram no mundo-fonte; os dados em si sao recarregados do zero do CSV.
REFERENCE_LIVE_WORLD_ID = "6b353c7665a9406698fd5cad"


def _build_stadium_sections(capacity: int) -> StadiumSections:
    capacity = max(capacity, 1000)
    arquibancada = round(capacity * 0.55)
    cadeira = round(capacity * 0.35)
    camarote = max(0, capacity - arquibancada - cadeira)
    return StadiumSections(
        arquibancada=SectionPrices(capacity=arquibancada, suggested_price=40, current_price=40),
        cadeira=SectionPrices(capacity=cadeira, suggested_price=90, current_price=90),
        camarote=SectionPrices(capacity=camarote, suggested_price=250, current_price=250),
    )


async def _reference_external_ids_by_country() -> dict[str, list[str]]:
    from models.team import Team as TeamModel
    teams = await TeamModel.find(
        TeamModel.world_id == REFERENCE_LIVE_WORLD_ID,
        TeamModel.country != None,  # noqa: E711
    ).to_list()
    by_country: dict[str, list[str]] = {c: [] for c in EUROPE_COUNTRIES}
    for team in teams:
        if team.country in EUROPE_COUNTRIES and team.external_id:
            by_country[team.country].append(team.external_id)
    return by_country


async def main():
    await init_db()

    db = Team.get_pymongo_collection().database
    for coll in ("teams", "players", "coaches", "stadiums"):
        res = await db[coll].delete_many({"world_id": WORLD_ID})
        print(f"Limpou {coll}: {res.deleted_count} doc(s)")

    by_country = await _reference_external_ids_by_country()

    teams_to_insert, players_to_insert, coaches_to_insert, stadiums_to_insert = [], [], [], []

    for country in EUROPE_COUNTRIES:
        external_ids = by_country.get(country, [])
        clubs = [c for c in svc.get_clubs_by_external_ids(set(external_ids))]
        print(f"{country}: {len(clubs)} clube(s) encontrados no dataset (de {len(external_ids)} esperados)")

        for club in clubs:
            capacity = club["stadium_capacity"] or 20000
            squad = sorted(svc.get_squad_for_club(club["external_id"]), key=lambda p: -p["overall"])
            squad_value = sum(p["market_value"] for p in squad)

            # Saldo inicial = 10% do valor do elenco (constante). Sem elenco,
            # cai no heuristico por capacidade do estadio.
            balance = round(squad_value * 0.10) if squad_value else capacity * 300

            transfer_profile = TransferProfile(preferred_market=["domestic", "latam", "europe"])
            team = Team(
                world_id=WORLD_ID,
                name=club["name"],
                country=club["country"],
                division=1,
                external_id=club["external_id"],
                source=svc.SOURCE_NAME,
                transfer_profile=transfer_profile,
                finances=ClubFinances(
                    balance=balance,
                    wage_budget=0,  # recalculado abaixo com a folha real
                    transfer_budget=round(balance * 0.4),
                    monthly_income=0,  # so existe de verdade apos o clone (patrocinios do mundo novo)
                    monthly_expenses=0,
                    monthly_balance=0,
                ),
            )
            team.id = ObjectId()

            stadium = None
            if club["stadium_name"]:
                stadium = Stadium(
                    world_id=WORLD_ID,
                    name=club["stadium_name"],
                    team_id=str(team.id),
                    city="", state="", country=club["country"],
                    capacity=capacity,
                    sections=_build_stadium_sections(capacity),
                )
                stadium.id = ObjectId()
                team.stadium_id = str(stadium.id)

            coach = Coach(
                world_id=WORLD_ID,
                name=club["coach_name"] or "Treinador Interino",
                nationality=club["country"],
                play_style=PlayStyle.POSSESSION,
                preferred_formation=Formation.F_4_3_3,
            )
            coach.id = ObjectId()
            team.coach_id = str(coach.id)

            # Estimativa interna so para moldar o teto por jogador em
            # calculate_monthly_salary (nao e' o teto final do clube).
            interim_wage_budget_annual = round(balance * 0.3)
            starter_ids, bench_ids = [], []
            gk_assigned = False
            squad_players = []
            for p in squad:
                is_starter = (p["position"] == "GK" and not gk_assigned) or (len(starter_ids) < 11 and p["position"] != "GK")
                is_starter = is_starter and len(starter_ids) < 11
                salary = svc.calculate_monthly_salary(
                    market_value=p["market_value"], age=p["age"], overall=p["overall"],
                    is_starter=is_starter, wage_budget_annual=interim_wage_budget_annual,
                )
                player = Player(
                    world_id=WORLD_ID, name=p["name"], age=p["age"], nationality=p["nationality"],
                    position=p["position"], team_id=str(team.id), overall=p["overall"],
                    potential=p["potential"], market_value=p["market_value"], salary=salary,
                    attributes=PlayerAttributes(**p["attributes"]),
                )
                player.id = ObjectId()
                squad_players.append(player)
                if is_starter:
                    starter_ids.append(str(player.id))
                    if p["position"] == "GK":
                        gk_assigned = True
                else:
                    bench_ids.append(str(player.id))

            if squad_players:
                team.starter_ids = starter_ids
                team.bench_ids = bench_ids
                monthly_wage_bill = sum(int(pl.salary or 0) for pl in squad_players)
                team.finances.wage_budget = round(monthly_wage_bill * 1.15)

            teams_to_insert.append(team)
            players_to_insert.extend(squad_players)
            coaches_to_insert.append(coach)
            if stadium:
                stadiums_to_insert.append(stadium)

    def _dump(doc):
        data = doc.model_dump(mode="python", by_alias=True, exclude={"revision_id"})
        data["_id"] = doc.id
        return data

    if teams_to_insert:
        await db["teams"].insert_many([_dump(t) for t in teams_to_insert])
    if players_to_insert:
        await db["players"].insert_many([_dump(p) for p in players_to_insert])
    if coaches_to_insert:
        await db["coaches"].insert_many([_dump(c) for c in coaches_to_insert])
    if stadiums_to_insert:
        await db["stadiums"].insert_many([_dump(s) for s in stadiums_to_insert])

    print(f"\nTotal: {len(teams_to_insert)} clubes, {len(players_to_insert)} jogadores")

    await recalculate_world_prestige(WORLD_ID)
    print("Prestige recalculado para o mundo-fonte europeu.")


asyncio.run(main())
