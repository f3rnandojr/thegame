"""Importa jogadores de um CSV externo pra base (datasets usados pelos saves
novos) em Gerenciamento > Incluir jogadores. Nunca mexe num save existente -
so nos arquivos csv que `club_import_service` le pra montar clubes novos."""

import csv
import io
import shutil
import unicodedata
from datetime import date, datetime
from pathlib import Path

from engine.growth_engine import calc_overall, calc_market_value
from services import club_import_service as svc

MIN_SQUAD_SIZE = 18
MAX_SQUAD_SIZE = 30

# Posicoes aceitas no CSV de importacao (formato curto tipo FIFA), com os
# apelidos que o pedido pediu pra mapear.
IMPORT_POSITION_ALIASES = {
    "DM": "CDM", "CDM": "CDM",
    "CF": "ST", "ST": "ST",
    "SS": "CAM", "CAM": "CAM",
    "GK": "GK", "CB": "CB", "LB": "LB", "RB": "RB",
    "CM": "CM", "LW": "LW", "RW": "RW",
}

# Nomes de coluna aceitos no CSV (varias grafias/idiomas), por campo interno.
COLUMN_ALIASES = {
    "name": ["name", "nome", "player", "full_name"],
    "age": ["age", "idade"],
    "nationality": ["nationality", "nacionalidade", "country", "nation", "nation_name"],
    "position": ["position", "posicao", "pos"],
    "wage": ["wage", "salario_semanal", "weekly_wage", "salary"],
    "market_value": ["market_value", "valor", "value"],
}

ATTR_COLUMN_ALIASES = {
    "pace": ["pace", "pac", "velocidade"],
    "passing": ["passing", "pas", "passe"],
    "dribbling": ["dribbling", "dri", "drible"],
    "shooting": ["shooting", "sho", "finalizacao"],
    "defending": ["defending", "def", "defesa"],
    "tackling": ["tackling", "carrinho", "standing_tackle"],
    "aerial": ["aerial", "heading", "aereo"],
    "physical": ["physical", "phy", "fisico"],
    "stamina": ["stamina", "resistencia"],
    "composure": ["composure", "compostura"],
    "positioning": ["positioning", "posicionamento"],
    "reflexes": ["reflexes", "gk_reflexes"],
    "handling": ["handling", "gk_handling"],
    "distribution": ["distribution", "gk_kicking"],
}


def _norm_name(name: str) -> str:
    return svc._norm_name(name)


def _find_col(headers: list[str], aliases: list[str]) -> str | None:
    lower = {h.lower().strip(): h for h in headers}
    for alias in aliases:
        if alias in lower:
            return lower[alias]
    return None


def parse_csv(content: bytes) -> list[dict]:
    text = content.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    headers = reader.fieldnames or []
    col = {field: _find_col(headers, aliases) for field, aliases in COLUMN_ALIASES.items()}
    attr_col = {field: _find_col(headers, aliases) for field, aliases in ATTR_COLUMN_ALIASES.items()}

    rows = []
    for raw in reader:
        def get(field):
            c = col.get(field)
            return (raw.get(c) or "").strip() if c else ""

        name = get("name")
        if not name:
            continue
        try:
            age = int(float(get("age") or 0)) or 25
        except ValueError:
            age = 25
        nationality = get("nationality") or "Desconhecida"
        raw_position = (get("position") or "CM").upper()
        position = IMPORT_POSITION_ALIASES.get(raw_position, raw_position if raw_position in IMPORT_POSITION_ALIASES.values() else "CM")

        attrs = {}
        for field, c in attr_col.items():
            if not c:
                continue
            val = (raw.get(c) or "").strip()
            if val:
                try:
                    attrs[field] = max(1, min(99, round(float(val))))
                except ValueError:
                    pass

        weekly_wage = 0.0
        try:
            weekly_wage = float(get("wage") or 0)
        except ValueError:
            pass

        market_value_csv = 0
        try:
            market_value_csv = int(float(get("market_value") or 0))
        except ValueError:
            pass

        rows.append({
            "name": name,
            "age": age,
            "nationality": nationality,
            "position": position,
            "attributes": attrs,
            "weekly_wage": weekly_wage,
            "market_value_csv": market_value_csv,
        })
    return rows


def _fill_missing_attrs(position: str, attrs: dict, base_overall: int = 60) -> dict:
    """Completa os atributos que faltarem no CSV usando o mesmo gerador do
    import de clubes (em torno de um overall base), sem sobrescrever os que
    vieram preenchidos."""
    from services.club_import_service import _generate_attrs
    generated = _generate_attrs(position, base_overall)
    merged = dict(generated)
    merged.update(attrs)
    return merged


def build_review(csv_rows: list[dict], destination_external_id: str) -> dict:
    baseline_players = svc._load_players()
    destination_clubs = {c["external_id"]: c for c in svc._load_clubs()}
    destination = destination_clubs.get(destination_external_id)

    review_rows = []
    for i, row in enumerate(csv_rows):
        candidates = []
        name_key = _norm_name(row["name"])
        for p in baseline_players:
            if _norm_name(p["name"]) != name_key:
                continue
            if p["position"] != row["position"]:
                continue
            if abs(p["age"] - row["age"]) > 1:
                continue
            if _norm_name(p["nationality"]) != _norm_name(row["nationality"]):
                continue
            club = destination_clubs.get(p["club_external_id"])
            candidates.append({
                "player_id": p["external_id"],
                "current_club_id": p["club_external_id"],
                "current_club_name": club["name"] if club else p["club_external_id"],
                "overall": p["overall"],
            })

        attrs = _fill_missing_attrs(row["position"], row["attributes"])
        computed_overall = calc_overall(row["position"], attrs)
        estimated_value = row["market_value_csv"] or calc_market_value(computed_overall, row["age"])
        monthly_wage = round(row["weekly_wage"] * 52 / 12) if row["weekly_wage"] else None

        if len(candidates) == 1:
            default_action = "mover"
        elif len(candidates) > 1:
            default_action = "escolher"
        else:
            default_action = "criar"

        review_rows.append({
            "row_index": i,
            "name": row["name"],
            "age": row["age"],
            "nationality": row["nationality"],
            "position": row["position"],
            "computed_overall": computed_overall,
            "estimated_market_value": estimated_value,
            "estimated_monthly_wage": monthly_wage,
            "attributes": attrs,
            "candidates": candidates,
            "default_action": default_action,
        })

    dest_squad = svc.get_squad_for_club(destination_external_id) if destination else []
    return {
        "destination": {"external_id": destination_external_id, "name": destination["name"] if destination else None},
        "destination_current_squad_size": len(dest_squad),
        "rows": review_rows,
    }


def _backup_csv(path: Path) -> str | None:
    if not path.is_file():
        return None
    stamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    backup_path = path.with_name(f"{path.stem}.bak-{stamp}{path.suffix}")
    shutil.copy2(path, backup_path)
    return str(backup_path)


def _next_player_id(rows: list[dict]) -> str:
    max_id = 0
    for r in rows:
        try:
            max_id = max(max_id, int(r.get("player_id") or 0))
        except ValueError:
            continue
    return str(max_id + 1)


def _dob_from_age(age: int) -> str:
    year = date.today().year - age
    return f"{year}-06-30"


def apply_import(decisions: list[dict], destination_external_id: str) -> dict:
    """decisions: cada item e uma row do preview (build_review) + 'action'
    ('mover'|'criar'|'ignorar') e, se action=='mover', 'chosen_player_id'."""
    destination_clubs = {c["external_id"]: c for c in svc._load_clubs()}
    destination = destination_clubs.get(destination_external_id)
    if not destination:
        raise ValueError("Clube de destino nao encontrado na base.")

    backups = []
    players_backup = _backup_csv(svc.PLAYERS_CSV_PATH)
    if players_backup:
        backups.append(players_backup)
    fc27_backup = _backup_csv(svc.FC27_CSV_PATH)
    if fc27_backup:
        backups.append(fc27_backup)

    with svc.PLAYERS_CSV_PATH.open(encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fieldnames = reader.fieldnames
        all_rows = list(reader)

    with svc.FC27_CSV_PATH.open(encoding="utf-8-sig") as handle:
        fc27_reader = csv.DictReader(handle)
        fc27_fieldnames = fc27_reader.fieldnames
        fc27_rows = list(fc27_reader)

    moved, created, ignored = [], [], []
    origin_clubs_touched = set()

    for d in decisions:
        action = d.get("action")
        if action == "ignorar":
            ignored.append(d["name"])
            continue

        if action == "mover":
            pid = d.get("chosen_player_id") or (d["candidates"][0]["player_id"] if d["candidates"] else None)
            if not pid:
                continue
            origin_club_id = None
            for r in all_rows:
                if r.get("player_id") == pid:
                    origin_club_id = r.get("current_club_id")
                    r["current_club_id"] = destination_external_id
                    r["current_club_name"] = destination["name"]
                    r["current_club_domestic_competition_id"] = destination["competition_code"]
            if origin_club_id:
                origin_clubs_touched.add(origin_club_id)
            moved.append(d["name"])
            continue

        if action == "criar":
            new_id = _next_player_id(all_rows)
            new_row = {field: "" for field in fieldnames}
            new_row.update({
                "player_id": new_id,
                "first_name": d["name"].split(" ")[0],
                "last_name": " ".join(d["name"].split(" ")[1:]),
                "name": d["name"],
                "last_season": svc.CURRENT_SEASON,
                "current_club_id": destination_external_id,
                "current_club_name": destination["name"],
                "current_club_domestic_competition_id": destination["competition_code"],
                "country_of_citizenship": d["nationality"],
                "country_of_birth": d["nationality"],
                "date_of_birth": _dob_from_age(d["age"]),
                "sub_position": next((k for k, v in svc.SUB_POSITION_MAP.items() if v == d["position"]), ""),
                "position": d["position"],
                "market_value_in_eur": str(d["estimated_market_value"]),
                "highest_market_value_in_eur": str(d["estimated_market_value"]),
            })
            all_rows.append(new_row)

            fc27_row = {field: "" for field in fc27_fieldnames}
            attrs = d["attributes"]
            fc27_row.update({
                "base_id": new_id,
                "first_name": new_row["first_name"],
                "last_name": new_row["last_name"],
                "full_name": d["name"],
                "common_name": d["name"],
                "nation_name": d["nationality"],
                "position": d["position"],
                "rating": str(d["computed_overall"]),
                "pac": str(attrs.get("pace", 50)),
                "sho": str(attrs.get("shooting", 50)),
                "pas": str(attrs.get("passing", 50)),
                "dri": str(attrs.get("dribbling", 50)),
                "def": str(attrs.get("defending", 50)),
                "phy": str(attrs.get("physical", 50)),
                "standing_tackle": str(attrs.get("tackling", 50)),
                "sliding_tackle": str(attrs.get("tackling", 50)),
                "heading": str(attrs.get("aerial", 50)),
                "jumping": str(attrs.get("aerial", 50)),
                "strength": str(attrs.get("physical", 50)),
                "stamina": str(attrs.get("stamina", 50)),
                "composure": str(attrs.get("composure", 50)),
                "positioning": str(attrs.get("positioning", 50)),
                "gk_reflexes": str(attrs.get("reflexes", 50)),
                "gk_handling": str(attrs.get("handling", 50)),
                "gk_kicking": str(attrs.get("distribution", 50)),
            })
            fc27_rows.append(fc27_row)
            created.append(d["name"])
            continue

    with svc.PLAYERS_CSV_PATH.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(all_rows)

    with svc.FC27_CSV_PATH.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fc27_fieldnames)
        writer.writeheader()
        writer.writerows(fc27_rows)

    svc._load_clubs.cache_clear()
    svc._load_players.cache_clear()
    svc._load_fc27_index.cache_clear()

    return {
        "backups": backups,
        "moved": moved,
        "created": created,
        "ignored": ignored,
        "origin_clubs_touched": sorted(origin_clubs_touched),
    }


def compute_warnings(decisions: list[dict], destination_external_id: str) -> list[str]:
    destination_clubs = {c["external_id"]: c for c in svc._load_clubs()}
    destination = destination_clubs.get(destination_external_id)
    dest_squad = svc.get_squad_for_club(destination_external_id)
    dest_positions = {p["external_id"]: p["position"] for p in dest_squad}

    incoming = 0
    moved_out_by_club: dict[str, int] = {}
    dest_will_have_gk = any(pos == "GK" for pos in dest_positions.values())

    for d in decisions:
        action = d.get("action")
        if action == "ignorar":
            continue
        incoming += 1
        if d["position"] == "GK":
            dest_will_have_gk = True
        if action == "mover":
            pid = d.get("chosen_player_id") or (d["candidates"][0]["player_id"] if d["candidates"] else None)
            origin = next((c["current_club_id"] for c in d["candidates"] if c["player_id"] == pid), None)
            if origin:
                moved_out_by_club[origin] = moved_out_by_club.get(origin, 0) + 1

    warnings = []
    final_dest_size = len(dest_squad) + incoming
    if not dest_will_have_gk:
        warnings.append(f"{destination['name'] if destination else 'Destino'} ficaria sem nenhum goleiro.")
    if not (MIN_SQUAD_SIZE <= final_dest_size <= MAX_SQUAD_SIZE):
        warnings.append(f"{destination['name'] if destination else 'Destino'} ficaria com {final_dest_size} jogadores (fora de {MIN_SQUAD_SIZE}-{MAX_SQUAD_SIZE}).")

    for origin_id, n_out in moved_out_by_club.items():
        origin_club = destination_clubs.get(origin_id)
        origin_size = len(svc.get_squad_for_club(origin_id)) - n_out
        if origin_size < MIN_SQUAD_SIZE:
            warnings.append(f"{origin_club['name'] if origin_club else origin_id} ficaria com {origin_size} jogadores (menos de {MIN_SQUAD_SIZE}).")

    return warnings
