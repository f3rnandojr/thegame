from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from models.team import Team, TransferProfile
from models.club_finances import ClubFinances
from models.stadium import Stadium, StadiumSections, SectionPrices
from models.player import Player, PlayerAttributes
from models.coach import Coach, PlayStyle, Formation
from datetime import datetime

from services import club_import_service as svc
from services.contract_rules import auto_renew_club_sponsorships
from services.europe_lab_service import EUROPE_COUNTRIES
from services.prestige_service import recalculate_world_prestige

router = APIRouter(prefix="/club-import", tags=["club-import"])


def _norm_team_name(name: str) -> str:
    return (name or "").strip().lower()


async def _existing_team_names(world_id: str) -> set[str]:
    """Every team name already in this world, regardless of how it got there
    (baseline roster or a previous import) — so a club whose official name
    matches a team that already exists is never created a second time."""
    return {
        _norm_team_name(team.name)
        for team in await Team.find(Team.world_id == world_id).to_list()
        if team.name
    }


@router.get("/status")
async def status():
    return {"available": svc.available()}


@router.get("/countries")
async def countries():
    if not svc.available():
        raise HTTPException(404, "Arquivo de clubes nao encontrado no servidor.")
    return svc.list_countries()


@router.get("/clubs")
async def clubs(country: str, world_id: str = Query("legacy")):
    if not svc.available():
        raise HTTPException(404, "Arquivo de clubes nao encontrado no servidor.")
    candidates = svc.list_clubs(country)
    if not candidates:
        raise HTTPException(404, "Nenhum clube encontrado para este pais.")
    existing_ids = {
        team.external_id
        for team in await Team.find(
            Team.world_id == world_id,
            Team.source == svc.SOURCE_NAME,
        ).to_list()
        if team.external_id
    }
    existing_names = await _existing_team_names(world_id)
    return [
        {
            **club,
            "already_imported": (
                club["external_id"] in existing_ids
                or _norm_team_name(club["name"]) in existing_names
            ),
        }
        for club in candidates
    ]


class ImportClubsRequest(BaseModel):
    world_id: str
    external_ids: list[str]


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


@router.post("/clubs")
async def import_clubs(req: ImportClubsRequest):
    if not svc.available():
        raise HTTPException(404, "Arquivo de clubes nao encontrado no servidor.")
    requested = svc.get_clubs_by_external_ids(set(req.external_ids))
    if not requested:
        raise HTTPException(404, "Nenhum dos clubes informados foi encontrado no arquivo.")

    existing_ids = {
        team.external_id
        for team in await Team.find(
            Team.world_id == req.world_id,
            Team.source == svc.SOURCE_NAME,
        ).to_list()
        if team.external_id
    }
    existing_names = await _existing_team_names(req.world_id)

    created, skipped = [], []
    for club in requested:
        if club["external_id"] in existing_ids or _norm_team_name(club["name"]) in existing_names:
            skipped.append(club["name"])
            continue
        existing_names.add(_norm_team_name(club["name"]))

        capacity = club["stadium_capacity"] or 20000
        squad = sorted(svc.get_squad_for_club(club["external_id"]), key=lambda p: -p["overall"])
        squad_value = sum(p["market_value"] for p in squad)
        # Saldo inicial = 10% do valor do elenco (constante). Sem elenco (clube
        # sem dados), cai no heuristico por capacidade do estadio.
        balance = round(squad_value * 0.10) if squad_value else capacity * 300
        transfer_profile = TransferProfile()
        if club["country"] in EUROPE_COUNTRIES:
            transfer_profile = TransferProfile(preferred_market=["domestic", "latam", "europe"])
        team = Team(
            world_id=req.world_id,
            name=club["name"],
            country=club["country"],
            division=1,
            external_id=club["external_id"],
            source=svc.SOURCE_NAME,
            transfer_profile=transfer_profile,
            finances=ClubFinances(
                balance=balance,
                wage_budget=round(balance * 0.3),
                transfer_budget=round(balance * 0.4),
                monthly_income=round(balance * 0.02),
                monthly_expenses=round(balance * 0.017),
                monthly_balance=round(balance * 0.003),
            ),
        )
        await team.insert()

        if club["stadium_name"]:
            stadium = Stadium(
                world_id=req.world_id,
                name=club["stadium_name"],
                team_id=str(team.id),
                city="",
                state="",
                country=club["country"],
                capacity=capacity,
                sections=_build_stadium_sections(capacity),
            )

            await stadium.insert()
            team.stadium_id = str(stadium.id)
            await team.replace()

        coach = Coach(
            world_id=req.world_id,
            name=club["coach_name"] or "Treinador Interino",
            nationality=club["country"],
            play_style=PlayStyle.POSSESSION,
            preferred_formation=Formation.F_4_3_3,
        )
        await coach.insert()
        team.coach_id = str(coach.id)
        await team.replace()

        # Estimativa interna so para moldar o teto por jogador (nao e' o teto final do clube).
        wage_budget_annual = round(balance * 0.3)
        starter_ids, bench_ids = [], []
        gk_assigned = False
        squad_salaries = []
        for p in squad:
            is_starter = (p["position"] == "GK" and not gk_assigned) or (len(starter_ids) < 11 and p["position"] != "GK")
            is_starter = is_starter and len(starter_ids) < 11
            salary = svc.calculate_monthly_salary(
                market_value=p["market_value"],
                age=p["age"],
                overall=p["overall"],
                is_starter=is_starter,
                wage_budget_annual=wage_budget_annual,
            )
            player = Player(
                world_id=req.world_id,
                name=p["name"],
                age=p["age"],
                nationality=p["nationality"],
                position=p["position"],
                team_id=str(team.id),
                overall=p["overall"],
                potential=p["potential"],
                market_value=p["market_value"],
                salary=salary,
                attributes=PlayerAttributes(**p["attributes"]),
            )
            await player.insert()
            squad_salaries.append(salary)
            if is_starter:
                starter_ids.append(str(player.id))
                if p["position"] == "GK":
                    gk_assigned = True
            else:
                bench_ids.append(str(player.id))
        if squad:
            team.starter_ids = starter_ids
            team.bench_ids = bench_ids
            # Folha maxima = folha real do elenco x 1,15 (nao mais % do saldo).
            team.finances.wage_budget = round(sum(squad_salaries) * 1.15)
            await team.replace()

        created.append({"team_id": str(team.id), "name": club["name"], "players_imported": len(squad)})

    if created:
        await recalculate_world_prestige(req.world_id)
        created_ids = [row["team_id"] for row in created]
        await auto_renew_club_sponsorships(req.world_id, "2026", created_ids)
        from routes.finance_route import refresh_team_finance_snapshot
        season_start = datetime(2026, 1, 1)
        for team_id in created_ids:
            created_team = await Team.get(team_id)
            if created_team:
                await refresh_team_finance_snapshot(created_team, season_start)

    return {
        "status": "SUCCESS",
        "created": created,
        "created_count": len(created),
        "skipped": skipped,
        "skipped_count": len(skipped),
    }
