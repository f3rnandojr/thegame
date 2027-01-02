"""Reads the Transfermarkt clubs/players datasets (CSV) so clubs and their
squads can be imported, on demand, into a game world — one country at a
time, skipping anything already imported instead of overwriting it."""

import csv
import json
import os
import random
import re
import unicodedata
from datetime import date
from functools import lru_cache
from pathlib import Path

SOURCE_NAME = "transfermarkt-datasets"

BACKEND_ROOT = Path(__file__).resolve().parents[1]
DATASET_ROOT = BACKEND_ROOT.parent / "Date-teams" / "transfermarkt-datasets"
DEFAULT_CLUBS_CSV = DATASET_ROOT / "clubs.csv"
DEFAULT_COMPETITIONS_JSON = DATASET_ROOT / "data" / "competitions.json"
DEFAULT_PLAYERS_CSV = DATASET_ROOT / "players.csv"
DEFAULT_FC27_CSV = BACKEND_ROOT.parent / "Date-teams" / "data-players" / "fc27-players-2026-10-11.csv"

CLUBS_CSV_PATH = Path(os.getenv("CLUBS_CSV_PATH", str(DEFAULT_CLUBS_CSV)))
COMPETITIONS_JSON_PATH = Path(os.getenv("COMPETITIONS_JSON_PATH", str(DEFAULT_COMPETITIONS_JSON)))
PLAYERS_CSV_PATH = Path(os.getenv("PLAYERS_CSV_PATH", str(DEFAULT_PLAYERS_CSV)))
FC27_CSV_PATH = Path(os.getenv("FC27_CSV_PATH", str(DEFAULT_FC27_CSV)))

SUB_POSITION_MAP = {
    "Goalkeeper": "GK",
    "Centre-Back": "CB",
    "Right-Back": "RB",
    "Left-Back": "LB",
    "Defensive Midfield": "CDM",
    "Central Midfield": "CM",
    "Right Midfield": "CM",
    "Left Midfield": "CM",
    "Attacking Midfield": "CAM",
    "Right Winger": "RW",
    "Left Winger": "LW",
    "Second Striker": "ST",
    "Centre-Forward": "ST",
}

# Not present in data/competitions.json; filled in by hand.
EXTRA_COMPETITION_COUNTRY = {
    "COL1": "Colombia",
}

# The game's UI shows country names in pt-BR; competitions.json gives them in English.
PT_COUNTRY_NAMES = {
    "Austria": "Áustria",
    "Argentina": "Argentina",
    "Australia": "Austrália",
    "Belgium": "Bélgica",
    "Brazil": "Brasil",
    "Colombia": "Colômbia",
    "Croatia": "Croácia",
    "Czech Republic": "República Tcheca",
    "Denmark": "Dinamarca",
    "England": "Inglaterra",
    "France": "França",
    "Germany": "Alemanha",
    "Greece": "Grécia",
    "Italy": "Itália",
    "Japan": "Japão",
    "Korea, South": "Coreia do Sul",
    "Mexico": "México",
    "Netherlands": "Holanda",
    "Norway": "Noruega",
    "Poland": "Polônia",
    "Portugal": "Portugal",
    "Romania": "Romênia",
    "Russia": "Rússia",
    "Saudi Arabia": "Arábia Saudita",
    "Scotland": "Escócia",
    "Serbia": "Sérvia",
    "Spain": "Espanha",
    "Sweden": "Suécia",
    "Switzerland": "Suíça",
    "Türkiye": "Turquia",
    "Ukraine": "Ucrânia",
    "United States": "Estados Unidos",
}


@lru_cache(maxsize=1)
def _competition_country_map() -> dict[str, str]:
    mapping = dict(EXTRA_COMPETITION_COUNTRY)
    if not COMPETITIONS_JSON_PATH.is_file():
        return mapping
    with COMPETITIONS_JSON_PATH.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            entry = json.loads(line)
            href = entry.get("href") or ""
            code = href.rsplit("/", 1)[-1]
            country = entry.get("country_name")
            if code and country:
                mapping[code] = country
    return {code: PT_COUNTRY_NAMES.get(country, country) for code, country in mapping.items()}


@lru_cache(maxsize=1)
def _load_clubs() -> list[dict]:
    if not CLUBS_CSV_PATH.is_file():
        return []
    countries = _competition_country_map()
    clubs = []
    with CLUBS_CSV_PATH.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            competition_code = row.get("domestic_competition_id") or ""
            country = countries.get(competition_code)
            if not country:
                continue
            seats = row.get("stadium_seats") or "0"
            try:
                capacity = int(seats)
            except ValueError:
                capacity = 0
            clubs.append({
                "external_id": row["club_id"],
                "name": row["name"].strip(),
                "country": country,
                "competition_code": competition_code,
                "stadium_name": (row.get("stadium_name") or "").strip(),
                "stadium_capacity": capacity,
                "coach_name": (row.get("coach_name") or "").strip() or None,
            })
    clubs.sort(key=lambda club: club["name"])
    return clubs


def available() -> bool:
    return CLUBS_CSV_PATH.is_file()


def list_countries() -> list[dict]:
    counts: dict[str, int] = {}
    for club in _load_clubs():
        counts[club["country"]] = counts.get(club["country"], 0) + 1
    return [
        {"country": country, "club_count": count}
        for country, count in sorted(counts.items())
    ]


def list_clubs(country: str) -> list[dict]:
    return [club for club in _load_clubs() if club["country"] == country]


def get_clubs_by_external_ids(external_ids: set[str]) -> list[dict]:
    return [club for club in _load_clubs() if club["external_id"] in external_ids]


def _age_from_dob(dob: str) -> int:
    try:
        born = date.fromisoformat(dob[:10])
    except ValueError:
        return 25
    today = date.today()
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


PISO_MENSAL_LIGA = 15_000
TETO_FOLHA_PCT = 0.15


def calculate_monthly_salary(
    market_value: float,
    age: int,
    overall: float,
    is_starter: bool,
    wage_budget_annual: float = 0,
) -> int:
    """Salario anual = valor_mercado x taxa_base x mult_idade x mult_status,
    depois travado pelo teto da folha do clube e pelo piso da liga."""
    if overall >= 80:
        taxa_base = 0.24
    elif overall >= 65:
        taxa_base = 0.13
    else:
        taxa_base = 0.06

    if age <= 20:
        mult_idade = 0.65
    elif age <= 23:
        mult_idade = 0.85
    elif age <= 29:
        mult_idade = 1.00
    elif age <= 32:
        mult_idade = 1.15
    else:
        mult_idade = 1.30

    if overall >= 80:
        mult_status = 1.20
    elif is_starter:
        mult_status = 1.00
    elif overall >= 65:
        mult_status = 0.75
    elif age <= 20:
        mult_status = 0.35
    else:
        mult_status = 0.55

    salario_anual = market_value * taxa_base * mult_idade * mult_status

    if wage_budget_annual:
        salario_anual = min(salario_anual, wage_budget_annual * TETO_FOLHA_PCT)
    salario_anual = max(salario_anual, PISO_MENSAL_LIGA * 12)

    return round(salario_anual / 12)


def _estimate_overall(market_value: int, age: int) -> int:
    value_m = market_value / 1_000_000
    base = 50 + min(value_m, 150) ** 0.4 * 6
    if age < 23:
        base -= (23 - age) * 0.4
    elif age > 30:
        base -= (age - 30) * 0.8
    return max(45, min(94, round(base)))


def _norm_name(name: str) -> str:
    name = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    name = re.sub(r"[^a-z0-9 ]", "", name.lower())
    return re.sub(r"\s+", " ", name).strip()


@lru_cache(maxsize=1)
def _load_fc27_index() -> dict[str, dict]:
    if not FC27_CSV_PATH.is_file():
        return {}
    index: dict[str, dict] = {}
    with FC27_CSV_PATH.open(encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            for key in (row.get("full_name"), row.get("common_name"), f"{row.get('first_name','')} {row.get('last_name','')}"):
                nk = _norm_name(key or "")
                if nk and nk not in index:
                    index[nk] = row
    return index


def _avg_int(row: dict, *fields: str) -> int | None:
    values = [int(row[f]) for f in fields if row.get(f)]
    return round(sum(values) / len(values)) if values else None


def _attrs_from_fc27(row: dict) -> dict:
    g = lambda f, d=50: int(row[f]) if row.get(f) else d
    attrs = {
        "pace": g("pac"), "shooting": g("sho"), "passing": g("pas"),
        "dribbling": g("dri"), "defending": g("def"), "physical": g("phy"),
        "stamina": g("stamina"), "composure": g("composure"), "positioning": g("positioning"),
        "tackling": _avg_int(row, "standing_tackle", "sliding_tackle") or 50,
        "aerial": _avg_int(row, "heading", "jumping", "strength") or 50,
    }
    if row.get("position") == "GK":
        attrs.update({
            "reflexes": g("gk_reflexes"), "handling": g("gk_handling"), "distribution": g("gk_kicking"),
        })
    return attrs


from engine.growth_engine import POSITION_GROWABLE_ATTRS

_BASE_ATTR_KEYS = [
    "pace", "passing", "dribbling", "shooting", "defending", "tackling",
    "aerial", "physical", "stamina", "composure", "positioning",
]


def _generate_attrs(position: str, overall: int) -> dict:
    growable = set(POSITION_GROWABLE_ATTRS.get(position, []))
    attrs = {}
    for key in _BASE_ATTR_KEYS:
        bump = 4 if key in growable else -4
        attrs[key] = max(25, min(96, round(overall + bump + random.uniform(-4, 4))))
    if position == "GK":
        for key in ("reflexes", "handling", "distribution"):
            attrs[key] = max(25, min(96, round(overall + random.uniform(-3, 3))))
    return attrs


CURRENT_SEASON = "2025"  # most recent season in the dataset (no 2026/2027 rows exist)


@lru_cache(maxsize=1)
def _load_players() -> list[dict]:
    if not PLAYERS_CSV_PATH.is_file():
        return []
    latest_by_player: dict[str, dict] = {}
    with PLAYERS_CSV_PATH.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row.get("last_season") != CURRENT_SEASON:
                continue
            pid = row["player_id"]
            latest_by_player[pid] = row

    fc27_index = _load_fc27_index()
    players = []
    for row in latest_by_player.values():
        club_id = row.get("current_club_id")
        if not club_id:
            continue
        market_value = row.get("market_value_in_eur") or row.get("highest_market_value_in_eur") or "0"
        try:
            market_value = int(float(market_value))
        except ValueError:
            market_value = 0
        age = _age_from_dob(row.get("date_of_birth") or "")
        position = SUB_POSITION_MAP.get(row.get("sub_position") or "", "CM")
        name = (row.get("name") or "").strip() or f"{row.get('first_name','')} {row.get('last_name','')}".strip()

        fc27_row = fc27_index.get(_norm_name(name))
        overall = _estimate_overall(market_value or 500_000, age)
        if fc27_row:
            attributes = _attrs_from_fc27(fc27_row)
            if fc27_row.get("rating"):
                overall = int(fc27_row["rating"])
        else:
            attributes = _generate_attrs(position, overall)

        potential = overall if age >= 29 else min(94, overall + max(0, (27 - age)) * 2)
        players.append({
            "external_id": row["player_id"],
            "club_external_id": club_id,
            "name": name,
            "age": age,
            "nationality": row.get("country_of_citizenship") or row.get("country_of_birth") or "Brasil",
            "position": position,
            "market_value": market_value or 500_000,
            "overall": overall,
            "potential": max(overall, potential),
            "attributes": attributes,
        })
    return players


@lru_cache(maxsize=1)
def _players_by_club() -> dict[str, list[dict]]:
    index: dict[str, list[dict]] = {}
    for player in _load_players():
        index.setdefault(player["club_external_id"], []).append(player)
    return index


def get_squad_for_club(external_id: str) -> list[dict]:
    return _players_by_club().get(external_id, [])


# Formacao fixa (mesma forma usada na rotacao da CPU, services/... /
# routes/league_route.py) - usada pra escalar titulares por posicao em vez
# de so pegar os 11 de maior overall sem olhar a posicao.
LINEUP_FORMATION_SLOTS = [
    ("GK", 1), ("CB", 2), ("LB", 1), ("RB", 1),
    ("CDM", 1), ("CM", 2), ("CAM", 1),
    ("LW", 1), ("RW", 1), ("ST", 1),
]


def assign_lineup_by_formation(squad: list[dict]) -> tuple[list[int], list[int]]:
    """Recebe uma lista de jogadores (dicts com 'position' e 'overall') e
    devolve (indices_titulares, indices_reserva): o titular de cada posicao
    da formacao e sempre o de maior overall naquela posicao, sempre 1
    goleiro; o resto do elenco vira reserva."""
    by_position: dict[str, list[int]] = {}
    for idx, p in enumerate(squad):
        by_position.setdefault(p["position"], []).append(idx)
    for pos in by_position:
        by_position[pos].sort(key=lambda i: -squad[i]["overall"])

    starters: list[int] = []
    used = set()
    for position, count in LINEUP_FORMATION_SLOTS:
        for idx in by_position.get(position, []):
            if len([s for s in starters if squad[s]["position"] == position]) >= count:
                break
            if idx in used:
                continue
            starters.append(idx)
            used.add(idx)

    remaining = sorted(
        [i for i in range(len(squad)) if i not in used and squad[i]["position"] != "GK"],
        key=lambda i: -squad[i]["overall"],
    )
    for idx in remaining:
        if len(starters) >= 11:
            break
        starters.append(idx)
        used.add(idx)

    bench = [i for i in range(len(squad)) if i not in used]
    return starters, bench
