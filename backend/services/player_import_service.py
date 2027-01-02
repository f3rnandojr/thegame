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

# Traducao de nacionalidade pra desempate (nunca pra descartar candidato).
# A base usa nomes em ingles (dataset Transfermarkt); o CSV pode vir em
# portugues ou ingles — traduzimos nos dois sentidos antes de comparar.
_EXTRA_NATIONALITY_PT = {
    "Paraguay": "Paraguai", "Uruguay": "Uruguai", "Chile": "Chile",
    "Senegal": "Senegal", "Nigeria": "Nigéria", "Morocco": "Marrocos",
    "Algeria": "Argélia", "Egypt": "Egito", "Ivory Coast": "Costa do Marfim",
    "Cameroon": "Camarões", "Ghana": "Gana", "Ecuador": "Equador",
    "Peru": "Peru", "Bolivia": "Bolívia", "Venezuela": "Venezuela",
    "Wales": "País de Gales", "Ireland": "Irlanda", "Finland": "Finlândia",
    "Iceland": "Islândia", "Hungary": "Hungria", "Bulgaria": "Bulgária",
    "Slovakia": "Eslováquia", "Slovenia": "Eslovênia", "Bosnia": "Bósnia",
    "Albania": "Albânia", "Tunisia": "Tunísia", "Canada": "Canadá",
    "Jamaica": "Jamaica", "Qatar": "Catar", "Israel": "Israel",
}


def _nationality_translations() -> dict[str, str]:
    table = dict(svc.PT_COUNTRY_NAMES)
    table.update(_EXTRA_NATIONALITY_PT)
    reversed_table = {v: k for k, v in table.items()}
    combined = dict(table)
    combined.update(reversed_table)
    return combined


_NATIONALITY_TRANSLATIONS = _nationality_translations()


def _nationality_matches(a: str, b: str) -> bool:
    na, nb = _norm_name(a), _norm_name(b)
    if na == nb:
        return True
    translated_a = _NATIONALITY_TRANSLATIONS.get(a)
    translated_b = _NATIONALITY_TRANSLATIONS.get(b)
    if translated_a and _norm_name(translated_a) == nb:
        return True
    if translated_b and _norm_name(translated_b) == na:
        return True
    return False


# Grupos de posicao usados so pra desempate (nunca pra descartar candidato).
POSITION_GROUPS = {
    "GK": "gk",
    "CB": "def", "LB": "def", "RB": "def",
    "CDM": "mid", "CM": "mid", "CAM": "mid",
    "LW": "att", "RW": "att", "ST": "att",
}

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


def build_candidates(row: dict, baseline_players: list[dict], destination_clubs: dict) -> list[dict]:
    """Acha candidatos na base so pelo nome normalizado (sem acento/maiusculas),
    em qualquer clube. Nacionalidade (traduzindo pt/en), idade (+-1) e grupo de
    posicao so servem pra marcar 'match_quality' e ordenar - nunca descartam
    um candidato de nome igual."""
    name_key = _norm_name(row["name"])
    candidates = []
    for p in baseline_players:
        if _norm_name(p["name"]) != name_key:
            continue
        same_position = p["position"] == row["position"]
        same_group = POSITION_GROUPS.get(p["position"]) == POSITION_GROUPS.get(row["position"])
        same_age = abs(p["age"] - row["age"]) <= 1
        same_nationality = _nationality_matches(p["nationality"], row["nationality"])
        score = sum([same_position, same_age, same_nationality, same_group])
        club = destination_clubs.get(p["club_external_id"])
        candidates.append({
            "player_id": p["external_id"],
            "current_club_id": p["club_external_id"],
            "current_club_name": club["name"] if club else p["club_external_id"],
            "age": p["age"],
            "nationality": p["nationality"],
            "position": p["position"],
            "overall": p["overall"],
            "exact_match": same_position and same_age and same_nationality,
            "match_score": score,
        })
    candidates.sort(key=lambda c: -c["match_score"])
    return candidates


def search_players_by_name(query: str, limit: int = 30) -> list[dict]:
    """Busca manual ('Buscar na base'): nome contem a busca, em qualquer clube."""
    query_key = _norm_name(query)
    if not query_key:
        return []
    destination_clubs = {c["external_id"]: c for c in svc._load_clubs()}
    results = []
    for p in svc._load_players():
        if query_key not in _norm_name(p["name"]):
            continue
        club = destination_clubs.get(p["club_external_id"])
        results.append({
            "player_id": p["external_id"],
            "current_club_id": p["club_external_id"],
            "current_club_name": club["name"] if club else p["club_external_id"],
            "name": p["name"],
            "age": p["age"],
            "nationality": p["nationality"],
            "position": p["position"],
            "overall": p["overall"],
        })
        if len(results) >= limit:
            break
    return results


async def build_review_custom_team(csv_rows: list[dict], team_id: str) -> dict:
    from models.team import Team
    from models.player import Player

    team = await Team.get(team_id)
    if not team or team.external_id:
        raise ValueError("Time criado nao encontrado.")

    baseline_players = svc._load_players()
    destination_clubs = {c["external_id"]: c for c in svc._load_clubs()}
    existing_players = await Player.find(Player.world_id == team.world_id, Player.team_id == team_id).to_list()

    review_rows = []
    for i, row in enumerate(csv_rows):
        candidates = build_candidates(row, baseline_players, destination_clubs)
        attrs = _fill_missing_attrs(row["position"], row["attributes"])
        computed_overall = calc_overall(row["position"], attrs)
        estimated_value = row["market_value_csv"] or calc_market_value(computed_overall, row["age"])
        monthly_wage = round(row["weekly_wage"] * 52 / 12) if row["weekly_wage"] else None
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
            "default_action": "criar",
        })

    return {
        "destination": {"external_id": None, "name": team.name},
        "destination_current_squad_size": len(existing_players),
        "rows": review_rows,
    }


def build_review(csv_rows: list[dict], destination_external_id: str) -> dict:
    baseline_players = svc._load_players()
    destination_clubs = {c["external_id"]: c for c in svc._load_clubs()}
    destination = destination_clubs.get(destination_external_id)

    review_rows = []
    for i, row in enumerate(csv_rows):
        candidates = build_candidates(row, baseline_players, destination_clubs)

        attrs = _fill_missing_attrs(row["position"], row["attributes"])
        computed_overall = calc_overall(row["position"], attrs)
        estimated_value = row["market_value_csv"] or calc_market_value(computed_overall, row["age"])
        monthly_wage = round(row["weekly_wage"] * 52 / 12) if row["weekly_wage"] else None

        if len(candidates) == 1 and candidates[0]["exact_match"]:
            default_action = "mover"
        elif len(candidates) >= 1:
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
            if origin_club_id == destination_external_id:
                # Ja esta no clube de destino - nao e' uma movimentacao real.
                ignored.append(d["name"])
                continue
            for r in all_rows:
                if r.get("player_id") == pid:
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
    svc._players_by_club.cache_clear()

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
        if action == "mover":
            pid = d.get("chosen_player_id") or (d["candidates"][0]["player_id"] if d["candidates"] else None)
            origin = next((c["current_club_id"] for c in d["candidates"] if c["player_id"] == pid), None)
            if origin == destination_external_id:
                # Ja esta no clube de destino - nao entra nem como entrada nem como saida.
                continue
            if origin:
                moved_out_by_club[origin] = moved_out_by_club.get(origin, 0) + 1
        incoming += 1
        if d["position"] == "GK":
            dest_will_have_gk = True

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


# ── Jogadores duplicados ──────────────────────────────────────────────────

DISMISSED_DUPLICATES_PATH = Path(__file__).resolve().parent.parent / "data" / "dismissed_duplicates.json"


def _load_dismissed_pairs() -> set[tuple[str, str]]:
    if not DISMISSED_DUPLICATES_PATH.is_file():
        return set()
    import json
    with DISMISSED_DUPLICATES_PATH.open(encoding="utf-8") as handle:
        pairs = json.load(handle)
    return {tuple(sorted(pair)) for pair in pairs}


def _save_dismissed_pair(a: str, b: str) -> None:
    import json
    pairs = _load_dismissed_pairs()
    pairs.add(tuple(sorted([a, b])))
    DISMISSED_DUPLICATES_PATH.parent.mkdir(parents=True, exist_ok=True)
    with DISMISSED_DUPLICATES_PATH.open("w", encoding="utf-8") as handle:
        json.dump([list(pair) for pair in pairs], handle)


def _name_similarity(a: str, b: str) -> float:
    import difflib
    return difflib.SequenceMatcher(None, _norm_name(a), _norm_name(b)).ratio()


def list_possible_duplicates(min_similarity: float = 0.88) -> list[dict]:
    """Pares de jogadores da base com nome igual ou muito parecido, em
    clubes diferentes (mesmo clube com 2 jogadores de nome igual nao entra
    aqui - isso e' normal em elenco). Nunca exclui nada sozinho."""
    destination_clubs = {c["external_id"]: c for c in svc._load_clubs()}
    players = svc._load_players()
    dismissed = _load_dismissed_pairs()

    by_key: dict[str, list[dict]] = {}
    for p in players:
        key = _norm_name(p["name"])[:4]
        by_key.setdefault(key, []).append(p)

    pairs = []
    seen = set()
    for bucket in by_key.values():
        for i in range(len(bucket)):
            for j in range(i + 1, len(bucket)):
                a, b = bucket[i], bucket[j]
                if a["club_external_id"] == b["club_external_id"]:
                    continue
                sim = 1.0 if _norm_name(a["name"]) == _norm_name(b["name"]) else _name_similarity(a["name"], b["name"])
                if sim < min_similarity:
                    continue
                pair_key = tuple(sorted([a["external_id"], b["external_id"]]))
                if pair_key in seen or pair_key in dismissed:
                    continue
                seen.add(pair_key)

                def _as_side(p):
                    club = destination_clubs.get(p["club_external_id"])
                    return {
                        "player_id": p["external_id"],
                        "name": p["name"],
                        "club_name": club["name"] if club else p["club_external_id"],
                        "age": p["age"],
                        "nationality": p["nationality"],
                        "position": p["position"],
                        "overall": p["overall"],
                    }

                pairs.append({
                    "similarity": round(sim, 3),
                    "a": _as_side(a),
                    "b": _as_side(b),
                })
    pairs.sort(key=lambda pr: -pr["similarity"])
    return pairs


def dismiss_duplicate(player_id_a: str, player_id_b: str) -> None:
    _save_dismissed_pair(player_id_a, player_id_b)


_PLAYER_ATTR_FIELDS = {
    "pace", "passing", "dribbling", "shooting", "defending", "tackling",
    "aerial", "physical", "stamina", "composure", "positioning",
    "reflexes", "handling", "distribution",
}


async def list_custom_teams() -> list[dict]:
    """Times criados na mao (Criar Time), sem vinculo com a base de clubes
    nem com nenhum save - excecao pra aparecerem como destino em Incluir
    Jogadores, ja que nao tem external_id na base pra serem achados la."""
    from models.team import Team
    teams = await Team.find(Team.external_id == None).to_list()  # noqa: E711
    return [{"team_id": str(t.id), "name": t.name, "country": t.country} for t in teams]


async def apply_to_custom_team(decisions: list[dict], team_id: str) -> dict:
    """Mesma tela de conferencia do Incluir Jogadores, mas gravando direto
    no time criado na mao (Mongo), ja que ele nao existe na base CSV."""
    from models.team import Team
    from models.player import Player, PlayerAttributes

    team = await Team.get(team_id)
    if not team or team.external_id:
        raise ValueError("Time criado nao encontrado.")

    existing_players = await Player.find(Player.world_id == team.world_id, Player.team_id == team_id).to_list()
    baseline_by_id = {p["external_id"]: p for p in svc._load_players()}

    created, ignored = [], []
    for d in decisions:
        if d.get("action") == "ignorar":
            ignored.append(d["name"])
            continue

        # Se o usuario achou o jogador na base (candidato da lista ou "Buscar
        # na base"), usa os dados reais dele (overall/atributos/valor), nao
        # os recalculados a partir do CSV enviado - o CSV pode vir incompleto.
        found = baseline_by_id.get(d.get("chosen_player_id"))
        if found:
            name, age, nationality, position = found["name"], found["age"], found["nationality"], found["position"]
            overall, potential, market_value = found["overall"], found["potential"], found["market_value"]
            attrs_raw = {k: v for k, v in found["attributes"].items() if k in _PLAYER_ATTR_FIELDS}
        else:
            name, age, nationality, position = d["name"], d["age"], d["nationality"], d["position"]
            overall, potential, market_value = d["computed_overall"], d["computed_overall"], d["estimated_market_value"]
            attrs_raw = {k: v for k, v in d["attributes"].items() if k in _PLAYER_ATTR_FIELDS}

        player = Player(
            world_id=team.world_id, name=name, age=age, nationality=nationality,
            position=position, team_id=team_id, overall=overall,
            potential=potential, market_value=market_value,
            salary=d.get("estimated_monthly_wage") or 15000, attributes=PlayerAttributes(**attrs_raw),
        )
        await player.insert()
        existing_players.append(player)
        created.append(name)

    squad_for_lineup = [{"position": str(p.position.value if hasattr(p.position, "value") else p.position), "overall": p.overall} for p in existing_players]
    starter_idx, _bench_idx = svc.assign_lineup_by_formation(squad_for_lineup)
    starter_set = set(starter_idx)
    team.starter_ids = [str(existing_players[i].id) for i in starter_set]
    team.bench_ids = [str(p.id) for i, p in enumerate(existing_players) if i not in starter_set]
    await team.replace()

    return {"created": created, "ignored": ignored, "squad_size": len(existing_players)}


async def compute_warnings_custom_team(decisions: list[dict], team_id: str) -> list[str]:
    from models.team import Team
    from models.player import Player

    team = await Team.get(team_id)
    if not team:
        return []
    existing_players = await Player.find(Player.world_id == team.world_id, Player.team_id == team_id).to_list()
    has_gk = any(str(p.position.value if hasattr(p.position, "value") else p.position) == "GK" for p in existing_players)
    incoming = 0
    for d in decisions:
        if d.get("action") == "ignorar":
            continue
        incoming += 1
        if d["position"] == "GK":
            has_gk = True

    warnings = []
    final_size = len(existing_players) + incoming
    if not has_gk:
        warnings.append(f"{team.name} ficaria sem nenhum goleiro.")
    if not (MIN_SQUAD_SIZE <= final_size <= MAX_SQUAD_SIZE):
        warnings.append(f"{team.name} ficaria com {final_size} jogadores (fora de {MIN_SQUAD_SIZE}-{MAX_SQUAD_SIZE}).")
    return warnings


def delete_player_from_baseline(player_id: str) -> dict:
    """Exclui definitivamente um jogador da base (players.csv), com backup
    antes. So chamado quando o usuario confirma em 'Jogadores duplicados'."""
    backups = []
    players_backup = _backup_csv(svc.PLAYERS_CSV_PATH)
    if players_backup:
        backups.append(players_backup)

    with svc.PLAYERS_CSV_PATH.open(encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fieldnames = reader.fieldnames
        all_rows = [r for r in reader if r.get("player_id") != player_id]

    with svc.PLAYERS_CSV_PATH.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(all_rows)

    svc._load_players.cache_clear()
    svc._players_by_club.cache_clear()
    return {"backups": backups, "deleted_player_id": player_id}
