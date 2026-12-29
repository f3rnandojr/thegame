import asyncio
from motor.motor_asyncio import AsyncIOMotorClient
from beanie import init_beanie
from models.nationality import Nationality
from dotenv import load_dotenv
import os

load_dotenv()

NATIONALITIES = [
    ("Argentina",        "ARG"),
    ("Áustria",          "AUT"),
    ("Bélgica",          "BEL"),
    ("Brasil",           "BRA"),
    ("Chile",            "CHI"),
    ("Colômbia",         "COL"),
    ("Coreia do Sul",    "KOR"),
    ("Costa do Marfim",  "CIV"),
    ("Croácia",          "CRO"),
    ("Dinamarca",        "DEN"),
    ("Equador",          "ECU"),
    ("Escócia",          "SCO"),
    ("Espanha",          "ESP"),
    ("Estados Unidos",   "USA"),
    ("França",           "FRA"),
    ("Gales",            "WAL"),
    ("Gana",             "GHA"),
    ("Alemanha",         "GER"),
    ("Holanda",          "NED"),
    ("Inglaterra",       "ENG"),
    ("Irlanda",          "IRL"),
    ("Itália",           "ITA"),
    ("Japão",            "JPN"),
    ("Marrocos",         "MAR"),
    ("México",           "MEX"),
    ("Nigéria",          "NGA"),
    ("Noruega",          "NOR"),
    ("Paraguai",         "PAR"),
    ("Peru",             "PER"),
    ("Polônia",          "POL"),
    ("Portugal",         "POR"),
    ("Senegal",          "SEN"),
    ("Sérvia",           "SRB"),
    ("Suécia",           "SWE"),
    ("Suíça",            "SUI"),
    ("Turquia",          "TUR"),
    ("Ucrânia",          "UKR"),
    ("Uruguai",          "URU"),
    ("Venezuela",        "VEN"),
]


async def seed():
    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    mongo_db  = os.getenv("MONGO_DB",  "fmengine")
    client = AsyncIOMotorClient(mongo_uri)
    await init_beanie(database=client[mongo_db], document_models=[Nationality])

    added = 0
    for name, code in NATIONALITIES:
        exists = await Nationality.find_one(Nationality.code == code)
        if exists:
            print(f"  {code} já existe — pulando.")
            continue
        await Nationality(name=name, code=code).insert()
        added += 1

    print(f"seed_nationalities: {added} inserida(s), {len(NATIONALITIES) - added} já existia(m).")


if __name__ == "__main__":
    asyncio.run(seed())
