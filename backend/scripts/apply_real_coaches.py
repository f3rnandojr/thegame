"""De-para entre o CSV de treinadores reais (top 5 ligas europeias) e os
Coach já criados pela importação de clubes (Transfermarkt), para que o
estilo de jogo, formação, foco ofensivo, marcação, gestão e os atributos
(pressao_jogo -> pressing, bola_parada -> set_pieces) reflitam o treinador
real de cada clube.

Uso:
    python scripts/apply_real_coaches.py
    python scripts/apply_real_coaches.py --dry-run
    python scripts/apply_real_coaches.py --csv "C:/outro/arquivo.csv" --world-id 6b3453e2b1b095ba194596be

Só atualiza os campos presentes no CSV. Não inventa dados: um clube do CSV
que não existir no mundo (ou sem treinador vinculado) é listado e ignorado,
nunca criado ou adivinhado.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import os
import sys
import unicodedata

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from bson import ObjectId
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

DEFAULT_CSV = r"C:\Users\ferna\Downloads\treinadores_top5_ligas_2026_27.csv"
DEFAULT_WORLD_ID = "6b3453e2b1b095ba194596be"

# csv "clube" (coluna) -> nome exato do Team no banco, quando diferem.
# Times do CSV sem entrada aqui são comparados pelo nome normalizado direto.
CLUB_ALIASES = {
    ("Inglaterra", "Manchester Utd"): "Manchester United",
    ("Inglaterra", "Tottenham"): "Tottenham Hotspur",
    ("Inglaterra", "Newcastle"): "Newcastle United",
    ("Inglaterra", "Brighton"): "Brighton & Hove Albion",
    ("Inglaterra", "Nott'm Forest"): "Nottingham Forest",
    ("Inglaterra", "Bournemouth"): "AFC Bournemouth",
    ("Inglaterra", "Arsenal"): "Arsenal FC",
    ("Inglaterra", "Liverpool"): "Liverpool FC",
    ("Inglaterra", "Chelsea"): "Chelsea FC",
    ("Inglaterra", "Brentford"): "Brentford FC",
    ("Inglaterra", "Everton"): "Everton FC",
    ("Inglaterra", "Fulham"): "Fulham FC",
    ("Inglaterra", "Sunderland"): "Sunderland AFC",

    ("França", "PSG"): "Paris Saint-Germain",
    ("França", "Olympique de Marseille"): "Olympique Marseille",
    ("França", "Monaco"): "AS Monaco",
    ("França", "Lens"): "RC Lens",
    ("França", "Lille"): "LOSC Lille",
    ("França", "Lyon"): "Olympique Lyon",
    ("França", "Strasbourg"): "RC Strasbourg Alsace",
    ("França", "Rennes"): "Stade Rennais FC",
    ("França", "Nice"): "OGC Nice",
    ("França", "Brest"): "Stade Brestois 29",
    ("França", "Auxerre"): "AJ Auxerre",
    ("França", "Angers"): "Angers SCO",
    ("França", "Toulouse"): "FC Toulouse",

    ("Itália", "Inter de Milão"): "Inter Milan",
    ("Itália", "Napoli"): "SSC Napoli",
    ("Itália", "Juventus"): "Juventus FC",
    ("Itália", "Atalanta"): "Atalanta BC",
    ("Itália", "Roma"): "Associazione Sportiva Roma",
    ("Itália", "Lazio"): "Società Sportiva Lazio S.p.A.",
    ("Itália", "Fiorentina"): "ACF Fiorentina",
    ("Itália", "Bologna"): "Bologna Football Club 1909",
    ("Itália", "Como"): "Como 1907",
    ("Itália", "Genoa"): "Genoa CFC",
    ("Itália", "Udinese"): "Udinese Calcio",
    ("Itália", "Torino"): "Torino FC",
    ("Itália", "Parma"): "Parma Calcio 1913",
    ("Itália", "Cagliari"): "Cagliari Calcio",
    ("Itália", "Lecce"): "US Lecce",
    ("Itália", "Sassuolo"): "US Sassuolo",
    ("Itália", "Monza"): "AC Monza",
    ("Itália", "Frosinone"): "Frosinone Calcio",
    ("Itália", "Venezia"): "Venezia FC",

    ("Alemanha", "Bayer Leverkusen"): "Bayer 04 Leverkusen",
    ("Alemanha", "Bayern de Munique"): "Bayern Munich",
    ("Alemanha", "Werder Bremen"): "SV Werder Bremen",
    ("Alemanha", "TSG Hoffenheim"): "TSG 1899 Hoffenheim",
    ("Alemanha", "1. FC Köln"): "1.FC Köln",
    ("Alemanha", "Mainz 05"): "1.FSV Mainz 05",
    ("Alemanha", "Schalke 04"): "FC Schalke 04",
    ("Alemanha", "Union Berlin"): "1.FC Union Berlin",
    ("Alemanha", "Borussia M'gladbach"): "Borussia Mönchengladbach",

    ("Espanha", "Barcelona"): "FC Barcelona",
    ("Espanha", "Real Betis"): "Real Betis Balompié",
    ("Espanha", "Sevilla"): "Sevilla FC",
    ("Espanha", "Athletic Club"): "Athletic Bilbao",
    ("Espanha", "Villarreal"): "Villarreal CF",
    ("Espanha", "Espanyol"): "RCD Espanyol Barcelona",
    ("Espanha", "Deportivo da Coruña"): "Deportivo de La Coruña",
    ("Espanha", "Osasuna"): "CA Osasuna",
    ("Espanha", "Valencia"): "Valencia CF",
    ("Espanha", "Getafe"): "Getafe CF",
    ("Espanha", "Elche"): "Elche CF",
    ("Espanha", "Málaga"): "Málaga CF",
}

PLAY_STYLE_MAP = {
    "posse": "possession",
    "high press": "high_press",
    "contra atack": "counter_attack",
    "direto": "direct",
    "park the bus(retranca)": "park_the_bus",
}

# Formacoes do CSV sem suporte direto no jogo caem na mais parecida.
FORMATION_MAP = {
    "4-3-3": "4-3-3",
    "4-4-2": "4-4-2",
    "4-2-3-1": "4-2-3-1",
    "3-5-2": "3-5-2",
    "5-3-2": "5-3-2",
    "3-4-2-1": "3-5-2",   # linha de 3 + dupla de armadores -> 3-5-2
    "4-2-2-2": "4-4-2",   # meio-campo em caixa -> 4-4-2
}

FOCUS_MAP = {
    "misto": "mixed",
    "pelo meio": "central",
    "pelas laterais": "wide",
    "direto": "direct",
}

MARKING_MAP = {
    "agressiva": "aggressive",
    "normal": "normal",
    "hard": "hard",
}

MANAGEMENT_MAP = {
    "balanceada": "balanced",
    "agressiva": "aggressive",
    "conservative": "conservative",
}

NATIONALITY_MAP = {
    "espanhola": "Espanha", "italiana": "Itália", "argentina": "Argentina",
    "alemã": "Alemanha", "irlandesa": "Irlanda", "dinamarquesa": "Dinamarca",
    "escocesa": "Escócia", "inglesa": "Inglaterra", "nigeriana": "Nigéria",
    "croata": "Croácia", "francesa": "França", "brasileira": "Brasil",
    "portuguesa": "Portugal", "marroquina": "Marrocos", "romena": "Romênia",
    "americana": "Estados Unidos", "mexicana": "México", "suíça": "Suíça",
    "bósnia": "Bósnia", "chilena": "Chile", "belga": "Bélgica",
    "austríaca": "Áustria", "belga-inglesa": "Bélgica",
}


def norm(name: str) -> str:
    name = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    return name.strip().lower()


def resolve_team_name(country: str, csv_club: str) -> str:
    return CLUB_ALIASES.get((country, csv_club), csv_club)


async def run(csv_path: str, world_id: str, dry_run: bool) -> None:
    load_dotenv()
    client = AsyncIOMotorClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))
    database = client[os.getenv("MONGO_DB", "fmengine")]
    teams_col = database["teams"]
    coaches_col = database["coaches"]

    teams = await teams_col.find({"world_id": world_id}).to_list(length=None)
    teams_by_key = {(t.get("country"), norm(t.get("name", ""))): t for t in teams}

    updated, not_found, no_coach, bad_values = [], [], [], []

    with open(csv_path, encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            country = row["pais_liga"].strip()
            csv_club = row["clube"].strip()
            resolved_name = resolve_team_name(country, csv_club)
            team = teams_by_key.get((country, norm(resolved_name)))
            if not team:
                not_found.append(f"{country} / {csv_club}")
                continue

            coach_id = team.get("coach_id")
            if not coach_id:
                no_coach.append(f"{country} / {csv_club} ({team['name']})")
                continue

            style = row["estilo_jogo"].strip().lower()
            formation = row["formacao_preferida"].strip()
            focus = row["foco_ofensivo"].strip().lower()
            marking = row["marcacao"].strip().lower()
            management = row["gestao"].strip().lower()
            nationality_raw = row["nacionalidade"].strip().lower()

            if style not in PLAY_STYLE_MAP or formation not in FORMATION_MAP:
                bad_values.append(f"{country} / {csv_club}: estilo='{style}' formacao='{formation}'")
                continue

            update = {
                "name": row["treinador"].strip(),
                "nationality": NATIONALITY_MAP.get(nationality_raw, row["nacionalidade"].strip()),
                "play_style": PLAY_STYLE_MAP[style],
                "preferred_formation": FORMATION_MAP[formation],
                "attacking_focus": FOCUS_MAP.get(focus, "mixed"),
                "marking_style": MARKING_MAP.get(marking, "normal"),
                "game_management": MANAGEMENT_MAP.get(management, "balanced"),
                "attributes.pressing": int(row["pressao_jogo"]),
                "attributes.set_pieces": int(row["bola_parada"]),
            }

            updated.append(f"{team['name']}: {update['name']} ({update['play_style']}, {update['preferred_formation']})")
            if not dry_run:
                try:
                    mongo_id = ObjectId(coach_id)
                except Exception:
                    mongo_id = coach_id
                result = await coaches_col.update_one({"_id": mongo_id}, {"$set": update})
                if result.matched_count == 0:
                    bad_values.append(f"{country} / {csv_club}: coach_id={coach_id} não encontrado em coaches")

    print(f"Mundo: {world_id}\nArquivo: {csv_path}\nModo: {'DRY-RUN (nada gravado)' if dry_run else 'GRAVANDO'}\n")
    print(f"Atualizados: {len(updated)}")
    for line in updated:
        print(f"  OK  {line}")
    if bad_values:
        print(f"\nValores fora do de-para (não aplicados): {len(bad_values)}")
        for line in bad_values:
            print(f"  ??  {line}")
    if no_coach:
        print(f"\nTime sem treinador vinculado (ignorado): {len(no_coach)}")
        for line in no_coach:
            print(f"  --  {line}")
    if not_found:
        print(f"\nClube do CSV não encontrado neste mundo (ignorado): {len(not_found)}")
        for line in not_found:
            print(f"  xx  {line}")

    client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", default=DEFAULT_CSV)
    parser.add_argument("--world-id", default=DEFAULT_WORLD_ID)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    asyncio.run(run(args.csv, args.world_id, args.dry_run))
