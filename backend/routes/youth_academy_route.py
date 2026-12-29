import random
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException, Query
from models.youth_academy import YouthAcademy, LEVEL_CONFIG, LEVEL_ORDER
from models.player import Player, PlayerAttributes, Position, TacticalRole, PlayerStatus
from models.team import Team
from models.transaction import Transaction
from engine.growth_engine import calc_market_value
from services.world_scope import get_in_world

router = APIRouter(prefix="/youth-academy", tags=["youth_academy"])

# ── Name pool ──────────────────────────────────────────────────────────────────

_FIRST = [
    "Gabriel", "Lucas", "Matheus", "Pedro", "Vitor", "Felipe", "Rafael", "Bruno",
    "Gustavo", "Diego", "Eduardo", "Renan", "Thiago", "Allan", "Caio", "Murilo",
    "Cauê", "João", "André", "Rodrigo", "Leandro", "Diogo", "Wendel", "Luan",
    "Rhuan", "Igor", "Arthur", "Kaio", "Yago", "Jhon", "Guilherme", "Carlos",
]
_LAST = [
    "Silva", "Santos", "Oliveira", "Ferreira", "Costa", "Pereira", "Alves",
    "Lima", "Rocha", "Souza", "Nascimento", "Carvalho", "Araújo", "Ribeiro",
    "Martins", "Rodrigues", "Gomes", "Dias", "Barbosa", "Moura", "Campos",
    "Cunha", "Freitas", "Lopes", "Melo", "Pinto", "Cruz", "Ramos", "Borges",
]

# ── Position pool (weighted for realism) ──────────────────────────────────────

_POSITIONS = (
    [Position.GK]  * 1 +
    [Position.CB]  * 3 +
    [Position.LB]  * 2 +
    [Position.RB]  * 2 +
    [Position.CDM] * 2 +
    [Position.CM]  * 3 +
    [Position.CAM] * 2 +
    [Position.LW]  * 1 +
    [Position.RW]  * 1 +
    [Position.ST]  * 3
)

# ── Default tactical role per position ────────────────────────────────────────

_DEFAULT_ROLE = {
    Position.GK:  TacticalRole.TRADITIONAL,
    Position.CB:  TacticalRole.STOPPER,
    Position.LB:  TacticalRole.FULL_BACK,
    Position.RB:  TacticalRole.FULL_BACK,
    Position.CDM: TacticalRole.ANCHOR,
    Position.CM:  TacticalRole.BOX_TO_BOX,
    Position.CAM: TacticalRole.ADVANCED_PLAYMAKER,
    Position.LW:  TacticalRole.WINGER,
    Position.RW:  TacticalRole.WINGER,
    Position.ST:  TacticalRole.ADVANCED_FORWARD,
}

# ── Attribute weights per position (which stats matter most) ──────────────────

_ATTR_WEIGHTS = {
    Position.GK:  dict(reflexes=2.0, handling=2.0, distribution=1.5, composure=1.5, positioning=1.0,
                       pace=0.3, passing=0.5, dribbling=0.2, shooting=0.2, defending=0.3,
                       tackling=0.2, aerial=1.0, physical=0.8, stamina=0.8),
    Position.CB:  dict(defending=2.0, tackling=2.0, aerial=1.8, physical=1.5, composure=1.2,
                       positioning=1.5, pace=0.8, passing=0.7, dribbling=0.3, shooting=0.2,
                       stamina=1.0, reflexes=None, handling=None, distribution=None),
    Position.LB:  dict(pace=1.8, defending=1.5, tackling=1.3, stamina=1.5, passing=1.2,
                       dribbling=1.0, physical=1.0, composure=0.8, positioning=1.0,
                       aerial=0.8, shooting=0.3, reflexes=None, handling=None, distribution=None),
    Position.RB:  dict(pace=1.8, defending=1.5, tackling=1.3, stamina=1.5, passing=1.2,
                       dribbling=1.0, physical=1.0, composure=0.8, positioning=1.0,
                       aerial=0.8, shooting=0.3, reflexes=None, handling=None, distribution=None),
    Position.CDM: dict(tackling=1.8, defending=1.8, passing=1.5, composure=1.5, positioning=1.3,
                       physical=1.3, stamina=1.5, pace=0.8, dribbling=0.8, shooting=0.5,
                       aerial=1.0, reflexes=None, handling=None, distribution=None),
    Position.CM:  dict(passing=1.8, stamina=1.8, composure=1.5, dribbling=1.2, positioning=1.2,
                       physical=1.0, defending=1.0, tackling=1.0, pace=1.0, shooting=0.8,
                       aerial=0.7, reflexes=None, handling=None, distribution=None),
    Position.CAM: dict(dribbling=2.0, passing=1.8, shooting=1.5, composure=1.5, positioning=1.5,
                       pace=1.2, stamina=1.2, physical=0.8, defending=0.4, tackling=0.4,
                       aerial=0.6, reflexes=None, handling=None, distribution=None),
    Position.LW:  dict(pace=2.0, dribbling=2.0, shooting=1.5, passing=1.2, composure=1.2,
                       positioning=1.2, stamina=1.3, physical=0.7, defending=0.3, tackling=0.3,
                       aerial=0.5, reflexes=None, handling=None, distribution=None),
    Position.RW:  dict(pace=2.0, dribbling=2.0, shooting=1.5, passing=1.2, composure=1.2,
                       positioning=1.2, stamina=1.3, physical=0.7, defending=0.3, tackling=0.3,
                       aerial=0.5, reflexes=None, handling=None, distribution=None),
    Position.ST:  dict(shooting=2.0, positioning=2.0, pace=1.5, physical=1.5, composure=1.5,
                       dribbling=1.0, aerial=1.2, passing=0.8, stamina=1.0, defending=0.3,
                       tackling=0.3, reflexes=None, handling=None, distribution=None),
}


def _generate_attributes(position: Position, target_ovr: int) -> PlayerAttributes:
    weights = _ATTR_WEIGHTS[position]
    base_attrs = {}
    for attr, w in weights.items():
        if w is None:
            base_attrs[attr] = None
            continue
        # Spread ±12 around target, scaled by weight
        spread = int(12 * (w / 2.0))
        val = int(target_ovr + random.randint(-spread, spread))
        base_attrs[attr] = max(20, min(99, val))

    return PlayerAttributes(
        pace=base_attrs.get('pace') or target_ovr,
        passing=base_attrs.get('passing') or target_ovr,
        dribbling=base_attrs.get('dribbling') or target_ovr,
        shooting=base_attrs.get('shooting') or target_ovr,
        defending=base_attrs.get('defending') or target_ovr,
        tackling=base_attrs.get('tackling') or target_ovr,
        aerial=base_attrs.get('aerial') or target_ovr,
        physical=base_attrs.get('physical') or target_ovr,
        stamina=base_attrs.get('stamina') or target_ovr,
        composure=base_attrs.get('composure') or target_ovr,
        positioning=base_attrs.get('positioning') or target_ovr,
        reflexes=base_attrs.get('reflexes'),
        handling=base_attrs.get('handling'),
        distribution=base_attrs.get('distribution'),
    )




async def _create_youth_player(team_id: str, cfg: dict, world_id: str = "legacy") -> Player:
    position = random.choice(_POSITIONS)
    age = random.randint(17, 20)
    target_ovr = random.randint(cfg['ovr_min'], cfg['ovr_max'])
    # Potential: between target_ovr+5 and max_potential, with scout influence
    scout_bonus = int((cfg['scout_rating'] / 100) * 8)
    potential = random.randint(
        min(target_ovr + 5, cfg['max_potential']),
        cfg['max_potential'] + scout_bonus,
    )
    potential = min(potential, 99)

    name = f"{random.choice(_FIRST)} {random.choice(_LAST)}"
    attrs = _generate_attributes(position, target_ovr)
    contract_end = datetime.utcnow() + timedelta(days=365 * 3)

    player = Player(
        world_id=world_id,
        name=name,
        age=age,
        nationality="Brasil",
        nationality_code="BR",
        position=position,
        tactical_role=_DEFAULT_ROLE.get(position),
        team_id=team_id,
        attributes=attrs,
        overall=float(target_ovr),
        potential=potential,
        market_value=calc_market_value(target_ovr, age, potential),
        salary=5_000,
        contract_end=contract_end,
        status=PlayerStatus.CONTRATADO,
        moral=7.0,
        stamina=100,
        growth_rate=round(random.uniform(0.8, 1.4), 2),
        training_regimen="HEAVY",
    )
    await player.insert()
    return player


# ── Routes ────────────────────────────────────────────────────────────────────


@router.get("/{team_id}")
async def get_or_create_academy(team_id: str, world_id: str = Query("legacy")):
    team = await get_in_world(Team, team_id, world_id)
    if not team:
        raise HTTPException(404, "Time não encontrado")
    academy = await YouthAcademy.find_one(YouthAcademy.team_id == team_id, YouthAcademy.world_id == world_id)
    if not academy:
        academy = YouthAcademy(team_id=team_id, world_id=world_id)
        await academy.insert()
    return _academy_dict(academy)


@router.post("/{team_id}/upgrade")
async def upgrade_academy(team_id: str, to_level: str, world_id: str = Query("legacy")):
    if to_level not in LEVEL_CONFIG:
        raise HTTPException(400, f"Nível inválido: {to_level}")
    academy = await YouthAcademy.find_one(YouthAcademy.team_id == team_id, YouthAcademy.world_id == world_id)
    if not academy:
        academy = YouthAcademy(team_id=team_id, world_id=world_id)

    current_idx = LEVEL_ORDER.index(academy.level) if academy.level in LEVEL_ORDER else 0
    target_idx  = LEVEL_ORDER.index(to_level)
    if target_idx <= current_idx:
        raise HTTPException(400, "Só é possível fazer upgrade para um nível superior.")

    team = await get_in_world(Team, team_id, world_id)
    if not team:
        raise HTTPException(404, "Time não encontrado")

    cfg = LEVEL_CONFIG[to_level]
    upgrade_cost = cfg['monthly_cost'] * 6  # upfront cost = 6× monthly
    if team.finances.balance < upgrade_cost:
        raise HTTPException(400, f"Saldo insuficiente. Custo de upgrade: R$ {upgrade_cost:,}")

    team.finances.balance -= upgrade_cost
    await team.replace()

    tx = Transaction(
        world_id=world_id,
        team_id=team_id,
        team_name=team.name,
        type="debit",
        category="youth_academy",
        description=f"Upgrade base → {cfg['label']}",
        amount=-upgrade_cost,
        date=datetime.utcnow(),
        reference_type="youth_academy",
    )
    await tx.insert()

    academy.level = to_level
    academy.monthly_cost = cfg['monthly_cost']
    academy.scout_rating = cfg['scout_rating']
    if academy.id:
        await academy.replace()
    else:
        await academy.insert()

    return {"status": "upgraded", "academy": _academy_dict(academy), "upgrade_cost": upgrade_cost}


@router.post("/{team_id}/generate-intake")
async def generate_team_intake(team_id: str, season: int = 2027, world_id: str = Query("legacy")):
    academy = await YouthAcademy.find_one(YouthAcademy.team_id == team_id, YouthAcademy.world_id == world_id)
    if not academy:
        raise HTTPException(404, "Academia não encontrada para esse time.")

    if academy.last_intake_season == season:
        raise HTTPException(409, f"Fornada da temporada {season} já foi gerada.")

    cfg = LEVEL_CONFIG.get(academy.level, LEVEL_CONFIG['basico'])
    count = random.randint(2, 4)
    players = []
    for _ in range(count):
        p = await _create_youth_player(team_id, cfg, world_id)
        players.append({"id": str(p.id), "name": p.name, "position": p.position, "overall": p.overall, "potential": p.potential, "age": p.age})

    academy.last_intake_season = season
    await academy.replace()

    return {"status": "ok", "season": season, "count": count, "players": players}


@router.post("/generate-intake/all")
async def generate_all_intake(season: int = 2027, world_id: str = Query("legacy")):
    academies = await YouthAcademy.find(YouthAcademy.world_id == world_id).to_list()
    results = []
    for academy in academies:
        if academy.last_intake_season == season:
            continue
        cfg = LEVEL_CONFIG.get(academy.level, LEVEL_CONFIG['basico'])
        count = random.randint(2, 4)
        players = []
        for _ in range(count):
            p = await _create_youth_player(academy.team_id, cfg, world_id)
            players.append({"id": str(p.id), "name": p.name, "position": p.position, "overall": p.overall})
        academy.last_intake_season = season
        await academy.replace()
        results.append({"team_id": academy.team_id, "count": count, "players": players})
    return {"status": "ok", "total_teams": len(results), "results": results}


# ── Helper ────────────────────────────────────────────────────────────────────

def _academy_dict(a: YouthAcademy) -> dict:
    cfg = LEVEL_CONFIG.get(a.level, LEVEL_CONFIG['basico'])
    idx = LEVEL_ORDER.index(a.level) if a.level in LEVEL_ORDER else 0
    next_level = LEVEL_ORDER[idx + 1] if idx + 1 < len(LEVEL_ORDER) else None
    next_cfg = LEVEL_CONFIG[next_level] if next_level else None
    return {
        "id": str(a.id),
        "team_id": a.team_id,
        "level": a.level,
        "level_label": cfg['label'],
        "monthly_cost": a.monthly_cost,
        "scout_rating": a.scout_rating,
        "ovr_range": [cfg['ovr_min'], cfg['ovr_max']],
        "max_potential": cfg['max_potential'],
        "last_intake_season": a.last_intake_season,
        "next_level": next_level,
        "next_level_label": next_cfg['label'] if next_cfg else None,
        "next_level_cost": next_cfg['monthly_cost'] if next_cfg else None,
        "upgrade_cost": next_cfg['monthly_cost'] * 6 if next_cfg else None,
        "level_order": LEVEL_ORDER,
        "all_levels": {k: {**v} for k, v in LEVEL_CONFIG.items()},
    }
