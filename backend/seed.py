"""
Seed completo — 11 titulares + 7 reservas por time.
Execute: python seed.py
"""
import asyncio
from datetime import datetime
from motor.motor_asyncio import AsyncIOMotorClient
from beanie import init_beanie
from models.player import Player, PlayerAttributes, Position, TacticalRole, InjuryStatus, InjuryStatus
from models.coach  import Coach, CoachAttributes, PlayStyle, Formation
from models.team   import Team
from models.match  import Match
from models.stadium import Stadium, StadiumSections, SectionPrices
from models.club_finances import ClubFinances
from dotenv import load_dotenv
import os

load_dotenv()

# ─── REAL MADRID ───────────────────────────────────────────────────────────────

RM_COACH = dict(
    name="Álvaro Arbeloa", nationality="Spain",
    play_style=PlayStyle.HIGH_PRESS,
    preferred_formation=Formation.F_4_3_3,
    attributes=CoachAttributes(pressing=86, attacking_line=82, tempo=80, width=74, set_pieces=70),
    man_management=65,
    marking_style="normal",
    game_management="balanced",
)

# (name, age, nationality, position, tactical_role, is_captain, injury_proneness, recovery_time, attrs)
RM_STARTERS = [
    ("Thibaut Courtois",   33, "Belgium", Position.GK,  TacticalRole.TRADITIONAL_KEEPER, False, 8,  1.1,
     PlayerAttributes(pace=45,passing=72,dribbling=40,shooting=15,defending=18,tackling=16,
                      aerial=90,physical=84,stamina=68,composure=89,positioning=91,
                      reflexes=96,handling=93,distribution=84)),
    ("Dani Carvajal",      32, "Spain",   Position.RB,  TacticalRole.DEFENSIVE_FULLBACK, False, 14, 1.3,
     PlayerAttributes(pace=79,passing=75,dribbling=72,shooting=55,defending=82,tackling=80,
                      aerial=68,physical=76,stamina=80,composure=77,positioning=81)),
    ("Antonio Rudiger",    33, "Germany", Position.CB,  TacticalRole.STOPPER,            False, 5,  1.0,
     PlayerAttributes(pace=82,passing=74,dribbling=65,shooting=45,defending=91,tackling=90,
                      aerial=92,physical=91,stamina=84,composure=78,positioning=88)),
    ("David Alaba",        32, "Austria", Position.CB,  TacticalRole.LIBERO,    False, 16, 1.4,
     PlayerAttributes(pace=72,passing=80,dribbling=72,shooting=52,defending=87,tackling=84,
                      aerial=82,physical=80,stamina=78,composure=86,positioning=85)),
    ("Ferland Mendy",      31, "France",  Position.LB,  TacticalRole.DEFENSIVE_FULLBACK, False, 9,  1.1,
     PlayerAttributes(pace=84,passing=74,dribbling=76,shooting=48,defending=84,tackling=86,
                      aerial=73,physical=83,stamina=87,composure=77,positioning=81)),
    ("Aurelien Tchouameni",24, "France",  Position.CDM, TacticalRole.DEFENSIVE,          False, 6,  1.0,
     PlayerAttributes(pace=76,passing=78,dribbling=74,shooting=66,defending=84,tackling=86,
                      aerial=80,physical=86,stamina=88,composure=80,positioning=82)),
    ("Jude Bellingham",    22, "England", Position.CM,  TacticalRole.BOX_TO_BOX,         True,  6,  1.0,
     PlayerAttributes(pace=84,passing=88,dribbling=89,shooting=86,defending=78,tackling=80,
                      aerial=81,physical=86,stamina=92,composure=90,positioning=89)),
    ("Federico Valverde",  26, "Uruguay", Position.CM,  TacticalRole.BOX_TO_BOX,         False, 4,  1.0,
     PlayerAttributes(pace=84,passing=80,dribbling=78,shooting=76,defending=74,tackling=72,
                      aerial=70,physical=88,stamina=94,composure=82,positioning=80)),
    ("Rodrygo",            25, "Brazil",  Position.RW,  TacticalRole.WIDE_FORWARD,        False, 7,  1.0,
     PlayerAttributes(pace=90,passing=84,dribbling=91,shooting=85,defending=41,tackling=37,
                      aerial=62,physical=72,stamina=86,composure=86,positioning=88)),
    ("Vinicius Junior",    25, "Brazil",  Position.LW,  TacticalRole.WIDE_FORWARD,        False, 7,  1.0,
     PlayerAttributes(pace=97,passing=81,dribbling=95,shooting=87,defending=38,tackling=35,
                      aerial=68,physical=78,stamina=89,composure=84,positioning=90)),
    ("Kylian Mbappe",      27, "France",  Position.ST,  TacticalRole.TARGET_MAN,          False, 5,  1.0,
     PlayerAttributes(pace=99,passing=82,dribbling=94,shooting=95,defending=30,tackling=28,
                      aerial=77,physical=84,stamina=88,composure=91,positioning=96)),
]

RM_BENCH = [
    ("Andriy Lunin",       27, "Ukraine", Position.GK,  TacticalRole.TRADITIONAL_KEEPER, False, 5,  1.0,
     PlayerAttributes(pace=42,passing=70,dribbling=38,shooting=10,defending=14,tackling=12,
                      aerial=84,physical=80,stamina=65,composure=81,positioning=85,
                      reflexes=88,handling=86,distribution=79)),
    ("Eder Militao",       28, "Brazil",  Position.CB,  TacticalRole.STOPPER,            False, 10, 1.2,
     PlayerAttributes(pace=83,passing=76,dribbling=70,shooting=42,defending=89,tackling=90,
                      aerial=88,physical=87,stamina=82,composure=79,positioning=86)),
    ("Eduardo Camavinga",  23, "France",  Position.CDM, TacticalRole.BOX_TO_BOX,         False, 5,  1.0,
     PlayerAttributes(pace=82,passing=85,dribbling=86,shooting=74,defending=83,tackling=86,
                      aerial=70,physical=82,stamina=91,composure=84,positioning=83)),
    ("Arda Guler",         21, "Turkey",  Position.CAM, TacticalRole.ADVANCED_PLAYMAKER,  False, 6,  1.0,
     PlayerAttributes(pace=80,passing=88,dribbling=90,shooting=82,defending=42,tackling=38,
                      aerial=55,physical=64,stamina=78,composure=87,positioning=84)),
    ("Endrick",            20, "Brazil",  Position.ST,  TacticalRole.TARGET_MAN,          False, 5,  1.0,
     PlayerAttributes(pace=88,passing=74,dribbling=84,shooting=86,defending=32,tackling=30,
                      aerial=71,physical=81,stamina=82,composure=80,positioning=87)),
    ("Lucas Vazquez",      33, "Spain",   Position.RB,  TacticalRole.DEFENSIVE_FULLBACK, False, 8,  1.0,
     PlayerAttributes(pace=76,passing=72,dribbling=70,shooting=58,defending=78,tackling=76,
                      aerial=64,physical=74,stamina=82,composure=74,positioning=76)),
    ("Brahim Diaz",        26, "Morocco", Position.CAM, TacticalRole.ARMADOR_OFENSIVO,    False, 6,  1.0,
     PlayerAttributes(pace=82,passing=80,dribbling=88,shooting=76,defending=38,tackling=34,
                      aerial=52,physical=62,stamina=78,composure=80,positioning=80)),
]

# ─── BARCELONA ─────────────────────────────────────────────────────────────────

BARCA_COACH = dict(
    name="Hansi Flick", nationality="Germany",
    play_style=PlayStyle.POSSESSION,
    preferred_formation=Formation.F_4_2_3_1,
    attributes=CoachAttributes(pressing=90, attacking_line=88, tempo=84, width=79, set_pieces=76),
    man_management=78,
    marking_style="normal",
    game_management="balanced",
)

BARCA_STARTERS = [
    ("Joan Garcia",           25, "Spain",   Position.GK,  TacticalRole.DISTRIBUTOR,      False, 4,  1.0,
     PlayerAttributes(pace=42,passing=76,dribbling=41,shooting=12,defending=15,tackling=12,
                      aerial=82,physical=79,stamina=64,composure=83,positioning=86,
                      reflexes=88,handling=85,distribution=87)),
    ("Jules Kounde",          28, "France",  Position.RB,  TacticalRole.ATTACKING_FULLBACK,  False, 6,  1.0,
     PlayerAttributes(pace=85,passing=80,dribbling=78,shooting=50,defending=86,tackling=87,
                      aerial=80,physical=82,stamina=88,composure=84,positioning=85)),
    ("Ronald Araujo",         27, "Uruguay", Position.CB,  TacticalRole.STOPPER,             False, 9,  1.1,
     PlayerAttributes(pace=84,passing=76,dribbling=68,shooting=48,defending=90,tackling=91,
                      aerial=93,physical=92,stamina=85,composure=80,positioning=87)),
    ("Inigo Martinez",        33, "Spain",   Position.CB,  TacticalRole.LIBERO,     False, 7,  1.0,
     PlayerAttributes(pace=68,passing=76,dribbling=62,shooting=44,defending=86,tackling=84,
                      aerial=84,physical=82,stamina=76,composure=82,positioning=84)),
    ("Alejandro Balde",       23, "Spain",   Position.LB,  TacticalRole.ATTACKING_FULLBACK,  False, 5,  1.0,
     PlayerAttributes(pace=93,passing=78,dribbling=82,shooting=45,defending=81,tackling=83,
                      aerial=65,physical=79,stamina=92,composure=78,positioning=82)),
    ("Frenkie de Jong",       27, "Holland", Position.CDM, TacticalRole.RITMISTA,             False, 10, 1.2,
     PlayerAttributes(pace=78,passing=88,dribbling=84,shooting=68,defending=74,tackling=72,
                      aerial=74,physical=80,stamina=86,composure=88,positioning=84)),
    ("Marc Casado",           22, "Spain",   Position.CDM, TacticalRole.DEFENSIVE,           False, 4,  1.0,
     PlayerAttributes(pace=72,passing=82,dribbling=76,shooting=60,defending=80,tackling=82,
                      aerial=68,physical=76,stamina=84,composure=80,positioning=80)),
    ("Pedri",                 23, "Spain",   Position.CAM, TacticalRole.ADVANCED_PLAYMAKER,  False, 12, 1.3,
     PlayerAttributes(pace=80,passing=94,dribbling=92,shooting=78,defending=71,tackling=69,
                      aerial=55,physical=70,stamina=88,composure=95,positioning=91)),
    ("Lamine Yamal",          18, "Spain",   Position.RW,  TacticalRole.WIDE_FORWARD,         False, 4,  1.0,
     PlayerAttributes(pace=92,passing=85,dribbling=96,shooting=83,defending=40,tackling=35,
                      aerial=60,physical=68,stamina=84,composure=86,positioning=88)),
    ("Raphinha",              30, "Brazil",  Position.LW,  TacticalRole.WIDE_FORWARD,         False, 6,  1.0,
     PlayerAttributes(pace=89,passing=84,dribbling=87,shooting=85,defending=44,tackling=40,
                      aerial=63,physical=75,stamina=89,composure=84,positioning=87)),
    ("Robert Lewandowski",    37, "Poland",  Position.ST,  TacticalRole.TARGET_MAN,           True,  5,  1.0,
     PlayerAttributes(pace=74,passing=80,dribbling=84,shooting=94,defending=42,tackling=36,
                      aerial=91,physical=84,stamina=79,composure=96,positioning=97)),
]

BARCA_BENCH = [
    ("Marc-Andre ter Stegen", 34, "Germany", Position.GK,  TacticalRole.DISTRIBUTOR,          False, 6,  1.0,
     PlayerAttributes(pace=40,passing=88,dribbling=42,shooting=12,defending=14,tackling=10,
                      aerial=81,physical=76,stamina=62,composure=90,positioning=89,
                      reflexes=91,handling=90,distribution=93)),
    ("Pau Cubarsi",           18, "Spain",   Position.CB,  TacticalRole.LIBERO,      False, 4,  1.0,
     PlayerAttributes(pace=76,passing=78,dribbling=70,shooting=40,defending=84,tackling=82,
                      aerial=78,physical=76,stamina=82,composure=82,positioning=82)),
    ("Gavi",                  22, "Spain",   Position.CM,  TacticalRole.BOX_TO_BOX,           False, 11, 1.2,
     PlayerAttributes(pace=81,passing=86,dribbling=87,shooting=76,defending=77,tackling=80,
                      aerial=58,physical=74,stamina=93,composure=83,positioning=84)),
    ("Dani Olmo",             28, "Spain",   Position.CAM, TacticalRole.ADVANCED_PLAYMAKER,   False, 7,  1.0,
     PlayerAttributes(pace=82,passing=87,dribbling=88,shooting=84,defending=48,tackling=45,
                      aerial=60,physical=71,stamina=82,composure=88,positioning=86)),
    ("Ferran Torres",         27, "Spain",   Position.ST,  TacticalRole.TARGET_MAN,           False, 6,  1.0,
     PlayerAttributes(pace=84,passing=77,dribbling=82,shooting=83,defending=36,tackling=32,
                      aerial=70,physical=73,stamina=83,composure=81,positioning=85)),
    ("Eric Garcia",           24, "Spain",   Position.CB,  TacticalRole.STOPPER,              False, 5,  1.0,
     PlayerAttributes(pace=70,passing=76,dribbling=64,shooting=38,defending=82,tackling=80,
                      aerial=76,physical=74,stamina=78,composure=80,positioning=80)),
    ("Ansu Fati",             23, "Spain",   Position.LW,  TacticalRole.WIDE_FORWARD,          False, 13, 1.4,
     PlayerAttributes(pace=88,passing=76,dribbling=88,shooting=80,defending=36,tackling=32,
                      aerial=58,physical=66,stamina=72,composure=78,positioning=82)),
]

# ─── ATLÉTICO DE MADRID ────────────────────────────────────────────────────────

ATM_COACH = dict(
    name="Diego Simeone", nationality="Argentina",
    play_style=PlayStyle.COUNTER_ATTACK,
    preferred_formation=Formation.F_4_4_2,
    attributes=CoachAttributes(pressing=88, attacking_line=55, tempo=72, width=60, set_pieces=85),
    man_management=92,
    marking_style="hard",
    game_management="aggressive",
)

# (name, age, nationality, position, tactical_role, is_captain, injury_proneness, recovery_time, moral, attrs)
ATM_STARTERS = [
    ("Jan Oblak",         31, "Slovenia",  Position.GK,  TacticalRole.DISTRIBUTOR,      False, 6,  1.1, 8.7,
     PlayerAttributes(pace=35,passing=72,dribbling=28,shooting=10,defending=25,tackling=18,
                      aerial=86,physical=80,stamina=68,composure=92,positioning=95,
                      reflexes=96,handling=94,distribution=83)),
    ("Nahuel Molina",     26, "Argentina", Position.RB,  TacticalRole.ATTACKING_FULLBACK,  False, 10, 1.3, 8.1,
     PlayerAttributes(pace=86,passing=78,dribbling=79,shooting=68,defending=78,tackling=82,
                      aerial=68,physical=80,stamina=90,composure=80,positioning=84)),
    ("Robin Le Normand",  27, "Spain",     Position.CB,  TacticalRole.LIBERO,     False, 8,  1.2, 8.4,
     PlayerAttributes(pace=71,passing=79,dribbling=64,shooting=42,defending=90,tackling=89,
                      aerial=88,physical=86,stamina=81,composure=87,positioning=91)),
    ("David Hancko",      27, "Slovakia",  Position.CB,  TacticalRole.STOPPER,             False, 7,  1.1, 8.3,
     PlayerAttributes(pace=75,passing=76,dribbling=67,shooting=50,defending=88,tackling=87,
                      aerial=85,physical=88,stamina=84,composure=84,positioning=89)),
    ("Matteo Ruggeri",    25, "Italy",     Position.LB,  TacticalRole.ATTACKING_FULLBACK,  False, 9,  1.2, 7.9,
     PlayerAttributes(pace=82,passing=77,dribbling=76,shooting=58,defending=79,tackling=81,
                      aerial=70,physical=79,stamina=91,composure=77,positioning=83)),
    ("Koke",              32, "Spain",     Position.CM,  TacticalRole.DEEP_LYING_PLAYMAKER, True,  11, 1.5, 9.1,
     PlayerAttributes(pace=58,passing=89,dribbling=78,shooting=65,defending=76,tackling=77,
                      aerial=55,physical=70,stamina=82,composure=92,positioning=91)),
    ("Marcos Llorente",   29, "Spain",     Position.CM,  TacticalRole.BOX_TO_BOX,          False, 8,  1.1, 8.6,
     PlayerAttributes(pace=88,passing=82,dribbling=81,shooting=78,defending=79,tackling=81,
                      aerial=76,physical=87,stamina=95,composure=84,positioning=86)),
    ("Rodrigo De Paul",   30, "Argentina", Position.CM,  TacticalRole.BOX_TO_BOX,          False, 9,  1.1, 8.5,
     PlayerAttributes(pace=80,passing=84,dribbling=82,shooting=74,defending=74,tackling=76,
                      aerial=70,physical=82,stamina=88,composure=82,positioning=84)),
    ("Giuliano Simeone",  22, "Argentina", Position.RW,  TacticalRole.WIDE_FORWARD,        False, 12, 1.2, 8.2,
     PlayerAttributes(pace=84,passing=74,dribbling=79,shooting=73,defending=70,tackling=69,
                      aerial=65,physical=82,stamina=92,composure=76,positioning=82)),
    ("Antoine Griezmann", 33, "France",    Position.ST,  TacticalRole.FALSE_NINE,          False, 9,  1.4, 9.0,
     PlayerAttributes(pace=74,passing=91,dribbling=88,shooting=87,defending=62,tackling=58,
                      aerial=60,physical=72,stamina=81,composure=94,positioning=95)),
    ("Julian Alvarez",    24, "Argentina", Position.ST,  TacticalRole.TARGET_MAN,          False, 7,  1.0, 8.9,
     PlayerAttributes(pace=86,passing=81,dribbling=85,shooting=91,defending=58,tackling=52,
                      aerial=74,physical=83,stamina=90,composure=89,positioning=93)),
]

ATM_BENCH = [
    ("Alexander Sorloth", 29, "Norway",    Position.ST,  TacticalRole.TARGET_MAN,          False, 8,  1.1, 8.3,
     PlayerAttributes(pace=78,passing=70,dribbling=73,shooting=88,defending=45,tackling=40,
                      aerial=92,physical=91,stamina=82,composure=84,positioning=89)),
    ("Alex Baena",        24, "Spain",     Position.LW,  TacticalRole.WIDE_FORWARD,        False, 9,  1.1, 8.4,
     PlayerAttributes(pace=81,passing=88,dribbling=86,shooting=76,defending=61,tackling=60,
                      aerial=55,physical=72,stamina=84,composure=85,positioning=87)),
    ("Thiago Almada",     23, "Argentina", Position.CAM, TacticalRole.ADVANCED_PLAYMAKER,  False, 11, 1.2, 8.0,
     PlayerAttributes(pace=83,passing=86,dribbling=90,shooting=79,defending=52,tackling=50,
                      aerial=48,physical=68,stamina=80,composure=84,positioning=86)),
    ("Jose Gimenez",      29, "Uruguay",   Position.CB,  TacticalRole.STOPPER,             False, 16, 1.8, 7.8,
     PlayerAttributes(pace=69,passing=71,dribbling=58,shooting=40,defending=89,tackling=91,
                      aerial=91,physical=90,stamina=73,composure=82,positioning=88)),
    ("Johnny Cardoso",    23, "USA",       Position.CDM, TacticalRole.BALL_WINNER,         False, 8,  1.1, 8.0,
     PlayerAttributes(pace=75,passing=79,dribbling=73,shooting=65,defending=84,tackling=87,
                      aerial=78,physical=85,stamina=88,composure=80,positioning=85)),
    ("Juan Musso",        30, "Argentina", Position.GK,  TacticalRole.TRADITIONAL_KEEPER,  False, 7,  1.1, 7.7,
     PlayerAttributes(pace=33,passing=74,dribbling=24,shooting=8,defending=20,tackling=15,
                      aerial=84,physical=78,stamina=65,composure=84,positioning=88,
                      reflexes=87,handling=86,distribution=80)),
]

# ─── EXTRA BENCH — upsert, não destrói dados existentes ───────────────────────
# (name, age, nationality, position, tactical_role,
#  injury_proneness, recovery_time, moral, current_injury, attrs)

ATM_EXTRA_BENCH = [
    ("Nicolás González",  26, "Argentina", Position.LW,  TacticalRole.WIDE_FORWARD,        15, 1.6, 8.1,
     InjuryStatus(type="muscular", severity="minor", recovery_weeks=1, available_from="2025-10-01"),
     PlayerAttributes(pace=84,passing=77,dribbling=83,shooting=81,defending=58,tackling=55,
                      aerial=80,physical=83,stamina=86,composure=79,positioning=85)),
    ("Ademola Lookman",   27, "Nigeria",   Position.LW,  TacticalRole.WIDE_FORWARD,        10, 1.2, 8.5, None,
     PlayerAttributes(pace=92,passing=80,dribbling=91,shooting=84,defending=46,tackling=44,
                      aerial=62,physical=78,stamina=85,composure=83,positioning=87)),
    ("Pablo Barrios",     21, "Spain",     Position.CM,  TacticalRole.BALL_WINNER,          8, 1.1, 8.4, None,
     PlayerAttributes(pace=79,passing=84,dribbling=82,shooting=71,defending=78,tackling=80,
                      aerial=67,physical=79,stamina=91,composure=85,positioning=86)),
    ("Clement Lenglet",   29, "France",    Position.CB,  TacticalRole.LIBERO,     11, 1.4, 7.8, None,
     PlayerAttributes(pace=66,passing=82,dribbling=65,shooting=42,defending=84,tackling=83,
                      aerial=84,physical=80,stamina=74,composure=86,positioning=87)),
    ("Marc Pubill",       22, "Spain",     Position.RB,  TacticalRole.ATTACKING_FULLBACK,   7, 1.0, 7.9, None,
     PlayerAttributes(pace=83,passing=74,dribbling=76,shooting=59,defending=77,tackling=80,
                      aerial=79,physical=84,stamina=88,composure=75,positioning=81)),
    ("Obed Vargas",       20, "USA",       Position.CDM, TacticalRole.DEFENSIVE,            6, 1.0, 7.7, None,
     PlayerAttributes(pace=74,passing=81,dribbling=77,shooting=61,defending=79,tackling=82,
                      aerial=65,physical=76,stamina=87,composure=82,positioning=84)),
]

RM_EXTRA_BENCH = [
    ("Trent Alexander-Arnold", 27, "England",  Position.RB,  TacticalRole.INVERTED_FULLBACK,   10, 1.2, 8.8, None,
     PlayerAttributes(pace=82,passing=96,dribbling=84,shooting=78,defending=74,tackling=76,
                      aerial=68,physical=76,stamina=89,composure=92,positioning=90)),
    ("Alvaro Carreras",        22, "Spain",    Position.LB,  TacticalRole.ATTACKING_FULLBACK,   8, 1.0, 7.9, None,
     PlayerAttributes(pace=84,passing=77,dribbling=79,shooting=61,defending=78,tackling=81,
                      aerial=70,physical=80,stamina=91,composure=78,positioning=83)),
    ("Dean Huijsen",           20, "Spain",    Position.CB,  TacticalRole.LIBERO,      6, 1.0, 8.2, None,
     PlayerAttributes(pace=74,passing=84,dribbling=72,shooting=48,defending=86,tackling=85,
                      aerial=88,physical=85,stamina=79,composure=87,positioning=88)),
    ("Thiago Pitarch",         19, "Spain",    Position.CM,  TacticalRole.ARMADOR_OFENSIVO,     5, 1.0, 7.4, None,
     PlayerAttributes(pace=73,passing=82,dribbling=84,shooting=68,defending=60,tackling=58,
                      aerial=55,physical=67,stamina=79,composure=80,positioning=81)),
    ("Dani Ceballos",          29, "Spain",    Position.CM,  TacticalRole.RITMISTA,             12, 1.4, 8.0, None,
     PlayerAttributes(pace=68,passing=87,dribbling=85,shooting=70,defending=72,tackling=74,
                      aerial=58,physical=71,stamina=84,composure=89,positioning=86)),
]

BARCA_EXTRA_BENCH = [
    ("Marc Bernal",     18, "Spain",    Position.CDM, TacticalRole.DEEP_LYING_PLAYMAKER,  7, 1.1, 8.1, None,
     PlayerAttributes(pace=71,passing=86,dribbling=79,shooting=63,defending=82,tackling=84,
                      aerial=74,physical=81,stamina=87,composure=85,positioning=88)),
    ("Fermin Lopez",    22, "Spain",    Position.CM,  TacticalRole.BOX_TO_BOX,            8, 1.0, 8.5, None,
     PlayerAttributes(pace=81,passing=83,dribbling=84,shooting=82,defending=70,tackling=72,
                      aerial=65,physical=79,stamina=92,composure=83,positioning=87)),
    ("Marcus Rashford", 27, "England",  Position.LW,  TacticalRole.WIDE_FORWARD,         12, 1.3, 7.9, None,
     PlayerAttributes(pace=93,passing=78,dribbling=87,shooting=86,defending=42,tackling=40,
                      aerial=74,physical=82,stamina=84,composure=80,positioning=88)),
    ("Roony Bardghji",  19, "Sweden",   Position.RW,  TacticalRole.WIDE_FORWARD,          9, 1.1, 8.0, None,
     PlayerAttributes(pace=88,passing=79,dribbling=89,shooting=81,defending=45,tackling=43,
                      aerial=58,physical=71,stamina=82,composure=82,positioning=85)),
    ("Joao Cancelo",    31, "Portugal", Position.RB,  TacticalRole.INVERTED_FULLBACK,    10, 1.2, 8.2, None,
     PlayerAttributes(pace=82,passing=89,dribbling=86,shooting=74,defending=78,tackling=79,
                      aerial=68,physical=77,stamina=88,composure=90,positioning=87)),
    ("Gerard Martin",   25, "Spain",    Position.LB,  TacticalRole.DEFENSIVE_FULLBACK,    7, 1.0, 7.6, None,
     PlayerAttributes(pace=78,passing=75,dribbling=74,shooting=57,defending=77,tackling=80,
                      aerial=72,physical=79,stamina=86,composure=76,positioning=81)),
]

# ─── EXTRA BENCH — upsert, não destrói dados existentes ───────────────────────
# (name, age, nationality, position, tactical_role,
#  injury_proneness, recovery_time, moral, current_injury, attrs)

ATM_EXTRA_BENCH = [
    ("Nicolás González",  26, "Argentina", Position.LW,  TacticalRole.WIDE_FORWARD,        15, 1.6, 8.1,
     InjuryStatus(type="muscular", severity="minor", recovery_weeks=1, available_from="2025-10-01"),
     PlayerAttributes(pace=84,passing=77,dribbling=83,shooting=81,defending=58,tackling=55,
                      aerial=80,physical=83,stamina=86,composure=79,positioning=85)),
    ("Ademola Lookman",   27, "Nigeria",   Position.LW,  TacticalRole.WIDE_FORWARD,        10, 1.2, 8.5, None,
     PlayerAttributes(pace=92,passing=80,dribbling=91,shooting=84,defending=46,tackling=44,
                      aerial=62,physical=78,stamina=85,composure=83,positioning=87)),
    ("Pablo Barrios",     21, "Spain",     Position.CM,  TacticalRole.BALL_WINNER,          8, 1.1, 8.4, None,
     PlayerAttributes(pace=79,passing=84,dribbling=82,shooting=71,defending=78,tackling=80,
                      aerial=67,physical=79,stamina=91,composure=85,positioning=86)),
    ("Clement Lenglet",   29, "France",    Position.CB,  TacticalRole.LIBERO,     11, 1.4, 7.8, None,
     PlayerAttributes(pace=66,passing=82,dribbling=65,shooting=42,defending=84,tackling=83,
                      aerial=84,physical=80,stamina=74,composure=86,positioning=87)),
    ("Marc Pubill",       22, "Spain",     Position.RB,  TacticalRole.ATTACKING_FULLBACK,   7, 1.0, 7.9, None,
     PlayerAttributes(pace=83,passing=74,dribbling=76,shooting=59,defending=77,tackling=80,
                      aerial=79,physical=84,stamina=88,composure=75,positioning=81)),
    ("Obed Vargas",       20, "USA",       Position.CDM, TacticalRole.DEFENSIVE,            6, 1.0, 7.7, None,
     PlayerAttributes(pace=74,passing=81,dribbling=77,shooting=61,defending=79,tackling=82,
                      aerial=65,physical=76,stamina=87,composure=82,positioning=84)),
]

RM_EXTRA_BENCH = [
    ("Trent Alexander-Arnold", 27, "England",  Position.RB,  TacticalRole.INVERTED_FULLBACK,   10, 1.2, 8.8, None,
     PlayerAttributes(pace=82,passing=96,dribbling=84,shooting=78,defending=74,tackling=76,
                      aerial=68,physical=76,stamina=89,composure=92,positioning=90)),
    ("Alvaro Carreras",        22, "Spain",    Position.LB,  TacticalRole.ATTACKING_FULLBACK,   8, 1.0, 7.9, None,
     PlayerAttributes(pace=84,passing=77,dribbling=79,shooting=61,defending=78,tackling=81,
                      aerial=70,physical=80,stamina=91,composure=78,positioning=83)),
    ("Dean Huijsen",           20, "Spain",    Position.CB,  TacticalRole.LIBERO,      6, 1.0, 8.2, None,
     PlayerAttributes(pace=74,passing=84,dribbling=72,shooting=48,defending=86,tackling=85,
                      aerial=88,physical=85,stamina=79,composure=87,positioning=88)),
    ("Thiago Pitarch",         19, "Spain",    Position.CM,  TacticalRole.ARMADOR_OFENSIVO,     5, 1.0, 7.4, None,
     PlayerAttributes(pace=73,passing=82,dribbling=84,shooting=68,defending=60,tackling=58,
                      aerial=55,physical=67,stamina=79,composure=80,positioning=81)),
    ("Dani Ceballos",          29, "Spain",    Position.CM,  TacticalRole.RITMISTA,             12, 1.4, 8.0, None,
     PlayerAttributes(pace=68,passing=87,dribbling=85,shooting=70,defending=72,tackling=74,
                      aerial=58,physical=71,stamina=84,composure=89,positioning=86)),
]

BARCA_EXTRA_BENCH = [
    ("Marc Bernal",     18, "Spain",    Position.CDM, TacticalRole.DEEP_LYING_PLAYMAKER,  7, 1.1, 8.1, None,
     PlayerAttributes(pace=71,passing=86,dribbling=79,shooting=63,defending=82,tackling=84,
                      aerial=74,physical=81,stamina=87,composure=85,positioning=88)),
    ("Fermin Lopez",    22, "Spain",    Position.CM,  TacticalRole.BOX_TO_BOX,            8, 1.0, 8.5, None,
     PlayerAttributes(pace=81,passing=83,dribbling=84,shooting=82,defending=70,tackling=72,
                      aerial=65,physical=79,stamina=92,composure=83,positioning=87)),
    ("Marcus Rashford", 27, "England",  Position.LW,  TacticalRole.WIDE_FORWARD,         12, 1.3, 7.9, None,
     PlayerAttributes(pace=93,passing=78,dribbling=87,shooting=86,defending=42,tackling=40,
                      aerial=74,physical=82,stamina=84,composure=80,positioning=88)),
    ("Roony Bardghji",  19, "Sweden",   Position.RW,  TacticalRole.WIDE_FORWARD,          9, 1.1, 8.0, None,
     PlayerAttributes(pace=88,passing=79,dribbling=89,shooting=81,defending=45,tackling=43,
                      aerial=58,physical=71,stamina=82,composure=82,positioning=85)),
    ("Joao Cancelo",    31, "Portugal", Position.RB,  TacticalRole.INVERTED_FULLBACK,    10, 1.2, 8.2, None,
     PlayerAttributes(pace=82,passing=89,dribbling=86,shooting=74,defending=78,tackling=79,
                      aerial=68,physical=77,stamina=88,composure=90,positioning=87)),
    ("Gerard Martin",   25, "Spain",    Position.LB,  TacticalRole.DEFENSIVE_FULLBACK,    7, 1.0, 7.6, None,
     PlayerAttributes(pace=78,passing=75,dribbling=74,shooting=57,defending=77,tackling=80,
                      aerial=72,physical=79,stamina=86,composure=76,positioning=81)),
]

# ─── AERIAL THREAT MAP ────────────────────────────────────────────────────────

AERIAL_THREAT_MAP = {
    # Real Madrid
    "Antonio Rudiger":          "elite",
    "Dean Huijsen":             "elite",
    "Eder Militao":             "high",
    "Jude Bellingham":          "normal",
    "Aurelien Tchouameni":      "normal",
    "David Alaba":              "normal",
    "Ferland Mendy":            "normal",
    "Federico Valverde":        "normal",
    "Kylian Mbappe":            "normal",
    "Thibaut Courtois":         "normal",
    "Andriy Lunin":             "normal",
    "Eduardo Camavinga":        "normal",
    "Endrick":                  "normal",
    "Brahim Diaz":              "normal",
    "Trent Alexander-Arnold":   "normal",
    "Alvaro Carreras":          "normal",
    "Thiago Pitarch":           "normal",
    "Dani Ceballos":            "normal",
    "Dani Carvajal":            "low",
    "Rodrygo":                  "low",
    "Vinicius Junior":          "low",
    "Arda Guler":               "low",
    "Lucas Vazquez":            "low",
    # Barcelona
    "Ronald Araujo":            "elite",
    "Robert Lewandowski":       "elite",
    "Inigo Martinez":           "high",
    "Clement Lenglet":          "high",
    "Joan Garcia":              "normal",
    "Eric Garcia":              "normal",
    "Jules Kounde":             "normal",
    "Marc Casado":              "normal",
    "Marc-Andre ter Stegen":    "normal",
    "Pau Cubarsi":              "normal",
    "Gavi":                     "normal",
    "Dani Olmo":                "normal",
    "Ferran Torres":            "normal",
    "Marc Bernal":              "normal",
    "Fermin Lopez":             "normal",
    "Marcus Rashford":          "normal",
    "Gerard Martin":            "normal",
    "Frenkie de Jong":          "low",
    "Pedri":                    "low",
    "Lamine Yamal":             "low",
    "Raphinha":                 "low",
    "Alejandro Balde":          "low",
    "Ansu Fati":                "low",
    "Roony Bardghji":           "low",
    "Joao Cancelo":             "low",
    # Atletico Madrid
    "Robin Le Normand":         "elite",
    "David Hancko":             "elite",
    "Alexander Sorloth":        "elite",
    "Jose Gimenez":             "high",
    "Marcos Llorente":          "high",
    "Julian Alvarez":           "high",
    "Jan Oblak":                "normal",
    "Nahuel Molina":            "normal",
    "Matteo Ruggeri":           "normal",
    "Koke":                     "normal",
    "Rodrigo De Paul":          "normal",
    "Giuliano Simeone":         "normal",
    "Antoine Griezmann":        "normal",
    "Juan Musso":               "normal",
    "Nicolás González":         "normal",
    "Ademola Lookman":          "normal",
    "Pablo Barrios":            "normal",
    "Marc Pubill":              "normal",
    "Obed Vargas":              "normal",
    "Johnny Cardoso":           "normal",
    "Thiago Almada":            "low",
    "Alex Baena":               "low",
}

CONTRACT_DATES = {
    # Real Madrid
    "Thibaut Courtois":    datetime(2026, 6, 30),
    "Dani Carvajal":       datetime(2026, 6, 30),
    "Antonio Rudiger":     datetime(2026, 6, 30),
    "David Alaba":         datetime(2026, 6, 30),
    "Ferland Mendy":       datetime(2027, 6, 30),
    "Aurelien Tchouameni": datetime(2029, 6, 30),
    "Jude Bellingham":     datetime(2029, 6, 30),
    "Federico Valverde":   datetime(2027, 6, 30),
    "Rodrygo":             datetime(2028, 6, 30),
    "Vinicius Junior":     datetime(2027, 6, 30),
    "Kylian Mbappe":       datetime(2029, 6, 30),
    # Barcelona
    "Joan Garcia":         datetime(2029, 6, 30),
    "Jules Kounde":        datetime(2029, 6, 30),
    "Ronald Araujo":       datetime(2026, 6, 30),
    "Inigo Martinez":      datetime(2027, 6, 30),
    "Alejandro Balde":     datetime(2029, 6, 30),
    "Frenkie de Jong":     datetime(2027, 6, 30),
    "Marc Casado":         datetime(2029, 6, 30),
    "Pedri":               datetime(2026, 6, 30),
    "Lamine Yamal":        datetime(2026, 6, 30),
    "Raphinha":            datetime(2027, 6, 30),
    "Robert Lewandowski":  datetime(2026, 6, 30),
    # Atletico Madrid
    "Jan Oblak":           datetime(2028, 6, 30),
    "Nahuel Molina":       datetime(2028, 6, 30),
    "Robin Le Normand":    datetime(2029, 6, 30),
    "David Hancko":        datetime(2029, 6, 30),
    "Matteo Ruggeri":      datetime(2028, 6, 30),
    "Koke":                datetime(2026, 6, 30),
    "Marcos Llorente":     datetime(2027, 6, 30),
    "Rodrigo De Paul":     datetime(2027, 6, 30),
    "Giuliano Simeone":    datetime(2029, 6, 30),
    "Antoine Griezmann":   datetime(2027, 6, 30),
    "Julian Alvarez":      datetime(2029, 6, 30),
}

SALARIES = {
    # Real Madrid
    "Thibaut Courtois":    350000,
    "Dani Carvajal":       180000,
    "Antonio Rudiger":     200000,
    "David Alaba":         220000,
    "Ferland Mendy":       150000,
    "Aurelien Tchouameni": 180000,
    "Jude Bellingham":     300000,
    "Federico Valverde":   200000,
    "Rodrygo":             180000,
    "Vinicius Junior":     350000,
    "Kylian Mbappe":       750000,
    # Barcelona
    "Joan Garcia":         80000,
    "Jules Kounde":        180000,
    "Ronald Araujo":       200000,
    "Inigo Martinez":      120000,
    "Alejandro Balde":     100000,
    "Frenkie de Jong":     250000,
    "Marc Casado":         60000,
    "Pedri":               200000,
    "Lamine Yamal":        150000,
    "Raphinha":            200000,
    "Robert Lewandowski":  300000,
    # Atletico Madrid
    "Jan Oblak":           200000,
    "Nahuel Molina":       100000,
    "Robin Le Normand":    120000,
    "David Hancko":        100000,
    "Matteo Ruggeri":      80000,
    "Koke":                150000,
    "Marcos Llorente":     150000,
    "Rodrigo De Paul":     180000,
    "Giuliano Simeone":    80000,
    "Antoine Griezmann":   300000,
    "Julian Alvarez":      250000,
}

POTENTIAL_DATA = {
    # Real Madrid
    "Thibaut Courtois":    (92, 0.3),
    "Dani Carvajal":       (85, 0.3),
    "Antonio Rudiger":     (92, 0.3),
    "David Alaba":         (88, 0.3),
    "Ferland Mendy":       (84, 0.5),
    "Aurelien Tchouameni": (92, 1.2),
    "Jude Bellingham":     (97, 1.3),
    "Federico Valverde":   (93, 0.8),
    "Rodrygo":             (92, 1.0),
    "Vinicius Junior":     (95, 0.8),
    "Kylian Mbappe":       (99, 0.5),
    # Barcelona
    "Joan Garcia":         (88, 1.3),
    "Jules Kounde":        (91, 0.8),
    "Ronald Araujo":       (93, 0.8),
    "Inigo Martinez":      (85, 0.3),
    "Alejandro Balde":     (89, 1.2),
    "Frenkie de Jong":     (89, 0.5),
    "Marc Casado":         (87, 1.3),
    "Pedri":               (95, 1.2),
    "Lamine Yamal":        (99, 1.5),
    "Raphinha":            (92, 0.5),
    "Robert Lewandowski":  (92, 0.2),
    # Atletico Madrid
    "Jan Oblak":           (93, 0.3),
    "Nahuel Molina":       (87, 0.5),
    "Robin Le Normand":    (91, 0.5),
    "David Hancko":        (90, 0.8),
    "Matteo Ruggeri":      (87, 1.0),
    "Koke":                (88, 0.2),
    "Marcos Llorente":     (88, 0.3),
    "Rodrigo De Paul":     (89, 0.3),
    "Giuliano Simeone":    (91, 1.3),
    "Antoine Griezmann":   (91, 0.2),
    "Julian Alvarez":      (94, 0.8),
}


def get_potential_growth(name: str, age: int, overall: int):
    if name in POTENTIAL_DATA:
        return POTENTIAL_DATA[name]
    if age < 23:
        return min(overall + 15, 99), 1.5
    elif age <= 30:
        return min(overall + 8, 99), 0.8
    else:
        return min(overall + 2, 99), 0.2


def calculate_overall(position: str, attrs) -> int:
    p = position.upper()
    a = attrs
    if p == "GK":
        gk_attrs = [
            getattr(a, "reflexes", None),
            getattr(a, "handling", None),
            getattr(a, "composure", None),
            getattr(a, "distribution", None)
        ]
        if any(v is None for v in gk_attrs):
            return 0
        return round(
            a.reflexes * 0.3 + a.handling * 0.3 +
            a.composure * 0.2 + a.distribution * 0.2
        )
    elif p == "CB":
        return round(a.defending*0.3 + a.tackling*0.3 +
                     a.aerial*0.2 + a.physical*0.2)
    elif p in ("LB", "RB"):
        return round(a.tackling*0.25 + a.pace*0.25 +
                     a.defending*0.25 + a.passing*0.25)
    elif p == "CDM":
        return round(a.tackling*0.3 + a.defending*0.3 +
                     a.passing*0.2 + a.stamina*0.2)
    elif p == "CM":
        return round(a.passing*0.3 + a.stamina*0.25 +
                     a.tackling*0.2 + a.composure*0.25)
    elif p == "CAM":
        return round(a.passing*0.3 + a.dribbling*0.3 +
                     a.shooting*0.2 + a.composure*0.2)
    elif p in ("LW", "RW"):
        return round(a.pace*0.3 + a.dribbling*0.3 +
                     a.shooting*0.2 + a.passing*0.2)
    elif p == "ST":
        return round(a.shooting*0.35 + a.positioning*0.3 +
                     a.pace*0.2 + a.composure*0.15)
    return 0


# Valores em euro (convertidos de reais ÷ 6 nesta mesma conversao unica do baseline).
def calculate_market_value(overall: int, age: int, potential: int = 0) -> int:
    ovr = int(overall)
    if ovr >= 80:   base = 1_000_000
    elif ovr >= 75: base = 583_333
    elif ovr >= 70: base = 333_333
    elif ovr >= 65: base = 166_667
    elif ovr >= 60: base = 83_333
    else:           base = 33_333

    if age <= 19:   age_mult = 1.8
    elif age <= 21: age_mult = 1.5
    elif age <= 23: age_mult = 1.3
    elif age <= 26: age_mult = 1.1
    elif age <= 29: age_mult = 1.0
    elif age <= 32: age_mult = 0.7
    else:           age_mult = 0.4

    pot_bonus = 1.0
    if potential >= 82 and age <= 22:   pot_bonus = 1.3
    elif potential >= 78 and age <= 24: pot_bonus = 1.15

    return round(base * age_mult * pot_bonus)


# ─── SEED ──────────────────────────────────────────────────────────────────────

async def seed():
    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    mongo_db  = os.getenv("MONGO_DB",  "fmengine")
    print(f"Conectando em: {mongo_uri} / db: {mongo_db}")

    client = AsyncIOMotorClient(mongo_uri)
    await init_beanie(
        database=client[mongo_db],
        document_models=[Player, Coach, Team, Match]
    )

    # ── Real Madrid ──
    if await Team.find_one(Team.name == "Real Madrid"):
        print("Real Madrid já existe — pulando.")
    else:
        rm_coach = Coach(**RM_COACH)
        await rm_coach.insert()

        rm = Team(name="Real Madrid", coach_id=str(rm_coach.id), starter_ids=[], bench_ids=[])
        await rm.insert()

        starter_ids, bench_ids = [], []
        for name, age, nat, pos, role, is_cap, inj_prone, rec_time, attrs in RM_STARTERS:
            p = Player(name=name, age=age, nationality=nat, position=pos,
                       tactical_role=role, team_id=str(rm.id), attributes=attrs,
                       is_captain=is_cap, injury_proneness=inj_prone,
                       recovery_time=rec_time, moral=6.5)
            await p.insert()
            p.overall = calculate_overall(pos.value, attrs)
            p.market_value = calculate_market_value(p.overall, age)
            p.contract_end = CONTRACT_DATES.get(name, datetime(2027, 6, 30))
            p.salary = SALARIES.get(name, 13333)
            p.potential, p.growth_rate = get_potential_growth(name, age, p.overall)
            await p.save()
            starter_ids.append(str(p.id))

        for name, age, nat, pos, role, is_cap, inj_prone, rec_time, attrs in RM_BENCH:
            p = Player(name=name, age=age, nationality=nat, position=pos,
                       tactical_role=role, team_id=str(rm.id), attributes=attrs,
                       is_captain=is_cap, injury_proneness=inj_prone,
                       recovery_time=rec_time, moral=6.5)
            await p.insert()
            p.overall = calculate_overall(pos.value, attrs)
            p.market_value = calculate_market_value(p.overall, age)
            p.contract_end = CONTRACT_DATES.get(name, datetime(2027, 6, 30))
            p.salary = SALARIES.get(name, 13333)
            p.potential, p.growth_rate = get_potential_growth(name, age, p.overall)
            await p.save()
            bench_ids.append(str(p.id))

        rm.starter_ids = starter_ids
        rm.bench_ids   = bench_ids
        await rm.replace()
        print(f"Real Madrid: {len(starter_ids)} titulares + {len(bench_ids)} reservas")

    # ── Barcelona ──
    if await Team.find_one(Team.name == "Barcelona"):
        print("Barcelona já existe — pulando.")
    else:
        barca_coach = Coach(**BARCA_COACH)
        await barca_coach.insert()

        barca = Team(name="Barcelona", coach_id=str(barca_coach.id), starter_ids=[], bench_ids=[])
        await barca.insert()

        starter_ids, bench_ids = [], []
        for name, age, nat, pos, role, is_cap, inj_prone, rec_time, attrs in BARCA_STARTERS:
            p = Player(name=name, age=age, nationality=nat, position=pos,
                       tactical_role=role, team_id=str(barca.id), attributes=attrs,
                       is_captain=is_cap, injury_proneness=inj_prone,
                       recovery_time=rec_time, moral=6.5)
            await p.insert()
            p.overall = calculate_overall(pos.value, attrs)
            p.market_value = calculate_market_value(p.overall, age)
            p.contract_end = CONTRACT_DATES.get(name, datetime(2027, 6, 30))
            p.salary = SALARIES.get(name, 13333)
            p.potential, p.growth_rate = get_potential_growth(name, age, p.overall)
            await p.save()
            starter_ids.append(str(p.id))

        for name, age, nat, pos, role, is_cap, inj_prone, rec_time, attrs in BARCA_BENCH:
            p = Player(name=name, age=age, nationality=nat, position=pos,
                       tactical_role=role, team_id=str(barca.id), attributes=attrs,
                       is_captain=is_cap, injury_proneness=inj_prone,
                       recovery_time=rec_time, moral=6.5)
            await p.insert()
            p.overall = calculate_overall(pos.value, attrs)
            p.market_value = calculate_market_value(p.overall, age)
            p.contract_end = CONTRACT_DATES.get(name, datetime(2027, 6, 30))
            p.salary = SALARIES.get(name, 13333)
            p.potential, p.growth_rate = get_potential_growth(name, age, p.overall)
            await p.save()
            bench_ids.append(str(p.id))

        barca.starter_ids = starter_ids
        barca.bench_ids   = bench_ids
        await barca.replace()
        print(f"Barcelona: {len(starter_ids)} titulares + {len(bench_ids)} reservas")

    print("Seed concluído!")

async def seed_atletico():
    """Insere Atlético de Madrid apenas se ainda não existir no banco."""
    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    mongo_db  = os.getenv("MONGO_DB",  "fmengine")
    client = AsyncIOMotorClient(mongo_uri)
    await init_beanie(database=client[mongo_db], document_models=[Player, Coach, Team, Match])

    existing = await Team.find_one(Team.name == "Atletico Madrid")
    if existing:
        print("Atlético de Madrid já existe — pulando.")
        return

    atm_coach = Coach(**ATM_COACH)
    await atm_coach.insert()

    atm = Team(name="Atletico Madrid", coach_id=str(atm_coach.id), starter_ids=[], bench_ids=[])
    await atm.insert()

    starter_ids, bench_ids = [], []
    for name, age, nat, pos, role, is_cap, inj_prone, rec_time, moral, attrs in ATM_STARTERS:
        p = Player(name=name, age=age, nationality=nat, position=pos,
                   tactical_role=role, team_id=str(atm.id), attributes=attrs,
                   is_captain=is_cap, injury_proneness=inj_prone,
                   recovery_time=rec_time, moral=moral)
        await p.insert()
        p.overall = calculate_overall(pos.value, attrs)
        p.market_value = calculate_market_value(p.overall, age)
        p.contract_end = CONTRACT_DATES.get(name, datetime(2027, 6, 30))
        p.salary = SALARIES.get(name, 13333)
        p.potential, p.growth_rate = get_potential_growth(name, age, p.overall)
        await p.save()
        starter_ids.append(str(p.id))

    for name, age, nat, pos, role, is_cap, inj_prone, rec_time, moral, attrs in ATM_BENCH:
        p = Player(name=name, age=age, nationality=nat, position=pos,
                   tactical_role=role, team_id=str(atm.id), attributes=attrs,
                   is_captain=is_cap, injury_proneness=inj_prone,
                   recovery_time=rec_time, moral=moral)
        await p.insert()
        p.overall = calculate_overall(pos.value, attrs)
        p.market_value = calculate_market_value(p.overall, age)
        p.contract_end = CONTRACT_DATES.get(name, datetime(2027, 6, 30))
        p.salary = SALARIES.get(name, 13333)
        p.potential, p.growth_rate = get_potential_growth(name, age, p.overall)
        await p.save()
        bench_ids.append(str(p.id))

    atm.starter_ids = starter_ids
    atm.bench_ids   = bench_ids
    await atm.replace()
    print(f"Atlético de Madrid: {len(starter_ids)} titulares + {len(bench_ids)} reservas")


async def seed_extra_bench():
    """Adiciona reservas extras sem deletar dados existentes (upsert por nome+time)."""
    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    mongo_db  = os.getenv("MONGO_DB",  "fmengine")
    client = AsyncIOMotorClient(mongo_uri)
    await init_beanie(database=client[mongo_db], document_models=[Player, Coach, Team, Match])

    async def add_bench(team_name, players_data):
        team = await Team.find_one(Team.name == team_name)
        if not team:
            print(f"Time '{team_name}' não encontrado — pulando.")
            return
        added = 0
        for name, age, nat, pos, role, inj_prone, rec_time, moral, cur_inj, attrs in players_data:
            existing = await Player.find_one(Player.name == name, Player.team_id == str(team.id))
            if existing:
                print(f"  {name} já existe — pulando.")
                continue
            p = Player(
                name=name, age=age, nationality=nat, position=pos,
                tactical_role=role, team_id=str(team.id), attributes=attrs,
                is_captain=False, injury_proneness=inj_prone,
                recovery_time=rec_time, moral=moral,
                current_injury=cur_inj,
            )
            await p.insert()
            p.overall = calculate_overall(pos.value, attrs)
            p.market_value = calculate_market_value(p.overall, age)
            p.contract_end = CONTRACT_DATES.get(name, datetime(2027, 6, 30))
            p.salary = SALARIES.get(name, 13333)
            p.potential, p.growth_rate = get_potential_growth(name, age, p.overall)
            await p.save()
            team.bench_ids.append(str(p.id))
            added += 1
        if added:
            await team.replace()
            print(f"{team_name}: +{added} reserva(s) adicionada(s).")
        else:
            print(f"{team_name}: nenhum novo reserva.")

    await add_bench("Atletico Madrid", ATM_EXTRA_BENCH)
    await add_bench("Real Madrid",     RM_EXTRA_BENCH)
    await add_bench("Barcelona",       BARCA_EXTRA_BENCH)
    print("seed_extra_bench concluído!")


async def seed_aerial_threat():
    """Atualiza apenas aerial_threat via $set — não deleta nem altera outros campos."""
    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    mongo_db  = os.getenv("MONGO_DB",  "fmengine")
    client = AsyncIOMotorClient(mongo_uri)
    await init_beanie(database=client[mongo_db], document_models=[Player, Coach, Team, Match])

    collection = Player.get_pymongo_collection()
    updated = 0
    for name, threat in AERIAL_THREAT_MAP.items():
        result = await collection.update_one({"name": name}, {"$set": {"aerial_threat": threat}})
        if result.matched_count:
            updated += 1
        else:
            print(f"  [aerial_threat] '{name}' não encontrado — pulando.")
    print(f"seed_aerial_threat: {updated} jogadores atualizados.")


async def seed_cruzeiro():
    """Insere o Cruzeiro com estádio, finanças e elenco usando o esquema real do projeto."""
    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    mongo_db  = os.getenv("MONGO_DB",  "fmengine")
    client = AsyncIOMotorClient(mongo_uri)
    await init_beanie(
        database=client[mongo_db],
        document_models=[Player, Coach, Team, Match, Stadium]
    )

    cruzeiro = await Team.find_one(Team.name == "Cruzeiro Esporte Clube")
    if not cruzeiro:
        cruzeiro_coach = Coach(
            name="Artur Jorge",
            nationality="Portugal",
            play_style=PlayStyle.POSSESSION,
            preferred_formation=Formation.F_4_3_3,
            attributes=CoachAttributes(pressing=74, attacking_line=72, tempo=70, width=68, set_pieces=68),
            man_management=74,
            marking_style="normal",
            game_management="balanced",
        )
        await cruzeiro_coach.insert()

        finances = ClubFinances(
            balance=45_000_000,
            wage_budget=12_000_000,
            transfer_budget=25_000_000,
            monthly_income=15_000_000,
            monthly_expenses=13_000_000,
            monthly_balance=2_000_000,
        )

        cruzeiro = Team(
            name="Cruzeiro Esporte Clube",
            coach_id=str(cruzeiro_coach.id),
            country="Brasil",
            division=1,
            finances=finances,
            prestige=73,
            current_formation="4-3-3",
            starter_ids=[],
            bench_ids=[],
        )
        await cruzeiro.insert()

    if not await Stadium.find_one(Stadium.team_id == str(cruzeiro.id)):
        stadium = Stadium(
            name="Mineirão",
            nickname="Cruzeiro",
            team_id=str(cruzeiro.id),
            city="Belo Horizonte",
            state="Minas Gerais",
            country="Brasil",
            capacity=61_927,
            sections=StadiumSections(
                arquibancada=SectionPrices(capacity=50_000, suggested_price=60, current_price=60),
                cadeira=SectionPrices(capacity=10_000, suggested_price=120, current_price=120),
                camarote=SectionPrices(capacity=1_927, suggested_price=250, current_price=250),
            ),
            has_vip=True,
            has_skybox=True,
            renovation_year=2012,
        )
        await stadium.insert()
        cruzeiro.stadium_id = str(stadium.id)
        await cruzeiro.replace()

    starters = [
        "Cássio", "William", "Fabrício Bruno", "João Marcelo", "Kaua Moraes",
        "Romero Lucas", "Gérson", "Matheus Pereira", "Sinisterra Luis", "Bruno Rodrigues", "Kaio Jorge"
    ]
    bench = [
        "Otávio Costa", "Fagner", "Jonathan Jesus", "Villalba Lucas",
        "Lucas Silva", "Matheus Henrique", "Kenji", "Silva Lélis Rayan", "Wanderson"
    ]

    CRUZEIRO_PLAYERS = [
        {"name": "Cássio", "age": 39, "nationality": "Brasil", "position": "GK", "overall": 79, "market_value": 2_000_000, "salary": 650_000, "contract_end": "2027-12-31", "status": "contratado", "potential": 79, "growth_rate": 0.0, "moral": 80, "injury_proneness": 15, "recovery_time": 1.0, "attributes": {"pace": 35, "passing": 68, "dribbling": 42, "shooting": 30, "defending": 40, "tackling": 38, "aerial": 84, "physical": 75, "stamina": 70, "composure": 83, "positioning": 80, "reflexes": 82, "handling": 80, "distribution": 70}},
        {"name": "Otávio Costa", "age": 20, "nationality": "Brasil", "position": "GK", "overall": 65, "market_value": 500_000, "salary": 50_000, "contract_end": "2028-12-31", "status": "contratado", "potential": 76, "growth_rate": 3.0, "moral": 75, "injury_proneness": 10, "recovery_time": 1.0, "attributes": {"pace": 40, "passing": 58, "dribbling": 35, "shooting": 25, "defending": 32, "tackling": 30, "aerial": 70, "physical": 68, "stamina": 65, "composure": 60, "positioning": 64, "reflexes": 67, "handling": 64, "distribution": 60}},
        {"name": "Fabrício Bruno", "age": 30, "nationality": "Brasil", "position": "CB", "overall": 78, "market_value": 6_000_000, "salary": 500_000, "contract_end": "2027-12-31", "status": "contratado", "potential": 78, "growth_rate": 0.0, "moral": 80, "injury_proneness": 12, "recovery_time": 1.0, "attributes": {"pace": 78, "passing": 68, "dribbling": 58, "shooting": 40, "defending": 79, "tackling": 81, "aerial": 82, "physical": 82, "stamina": 83, "composure": 76, "positioning": 78, "reflexes": 0, "handling": 0, "distribution": 0}},
        {"name": "Fagner", "age": 37, "nationality": "Brasil", "position": "RB", "overall": 75, "market_value": 1_000_000, "salary": 400_000, "contract_end": "2026-12-31", "status": "contratado", "potential": 75, "growth_rate": 0.0, "moral": 75, "injury_proneness": 25, "recovery_time": 1.2, "attributes": {"pace": 66, "passing": 74, "dribbling": 72, "shooting": 60, "defending": 74, "tackling": 77, "aerial": 55, "physical": 72, "stamina": 70, "composure": 78, "positioning": 75, "reflexes": 0, "handling": 0, "distribution": 0}},
        {"name": "Jonathan Jesus", "age": 22, "nationality": "Brasil", "position": "CB", "overall": 69, "market_value": 1_200_000, "salary": 90_000, "contract_end": "2028-12-31", "status": "contratado", "potential": 77, "growth_rate": 3.0, "moral": 75, "injury_proneness": 10, "recovery_time": 1.0, "attributes": {"pace": 74, "passing": 62, "dribbling": 55, "shooting": 35, "defending": 70, "tackling": 72, "aerial": 73, "physical": 74, "stamina": 75, "composure": 67, "positioning": 68, "reflexes": 0, "handling": 0, "distribution": 0}},
        {"name": "João Marcelo", "age": 26, "nationality": "Brasil", "position": "CB", "overall": 73, "market_value": 2_500_000, "salary": 180_000, "contract_end": "2028-12-31", "status": "contratado", "potential": 76, "growth_rate": 1.0, "moral": 78, "injury_proneness": 14, "recovery_time": 1.0, "attributes": {"pace": 72, "passing": 65, "dribbling": 57, "shooting": 38, "defending": 74, "tackling": 75, "aerial": 78, "physical": 76, "stamina": 77, "composure": 71, "positioning": 73, "reflexes": 0, "handling": 0, "distribution": 0}},
        {"name": "Kaua Moraes", "age": 20, "nationality": "Brasil", "position": "LB", "overall": 67, "market_value": 800_000, "salary": 70_000, "contract_end": "2029-12-31", "status": "contratado", "potential": 76, "growth_rate": 3.0, "moral": 75, "injury_proneness": 10, "recovery_time": 1.0, "attributes": {"pace": 79, "passing": 63, "dribbling": 66, "shooting": 48, "defending": 65, "tackling": 67, "aerial": 60, "physical": 69, "stamina": 76, "composure": 64, "positioning": 66, "reflexes": 0, "handling": 0, "distribution": 0}},
        {"name": "Villalba Lucas", "age": 32, "nationality": "Argentina", "position": "CB", "overall": 75, "market_value": 1_800_000, "salary": 300_000, "contract_end": "2026-12-31", "status": "contratado", "potential": 75, "growth_rate": 0.0, "moral": 77, "injury_proneness": 18, "recovery_time": 1.1, "attributes": {"pace": 67, "passing": 68, "dribbling": 60, "shooting": 42, "defending": 76, "tackling": 77, "aerial": 75, "physical": 74, "stamina": 73, "composure": 75, "positioning": 76, "reflexes": 0, "handling": 0, "distribution": 0}},
        {"name": "William", "age": 31, "nationality": "Brasil", "position": "RB", "overall": 77, "market_value": 3_500_000, "salary": 350_000, "contract_end": "2027-12-31", "status": "contratado", "potential": 77, "growth_rate": 0.0, "moral": 82, "injury_proneness": 15, "recovery_time": 1.0, "attributes": {"pace": 77, "passing": 73, "dribbling": 74, "shooting": 62, "defending": 75, "tackling": 76, "aerial": 62, "physical": 75, "stamina": 82, "composure": 76, "positioning": 76, "reflexes": 0, "handling": 0, "distribution": 0}},
        {"name": "Gérson", "age": 29, "nationality": "Brasil", "position": "CM", "overall": 81, "market_value": 14_000_000, "salary": 900_000, "contract_end": "2028-12-31", "status": "contratado", "potential": 81, "growth_rate": 0.0, "moral": 85, "injury_proneness": 10, "recovery_time": 1.0, "attributes": {"pace": 75, "passing": 82, "dribbling": 83, "shooting": 72, "defending": 73, "tackling": 74, "aerial": 68, "physical": 78, "stamina": 83, "composure": 82, "positioning": 80, "reflexes": 0, "handling": 0, "distribution": 0}},
        {"name": "Lucas Silva", "age": 33, "nationality": "Brasil", "position": "CDM", "overall": 74, "market_value": 1_000_000, "salary": 250_000, "contract_end": "2026-12-31", "status": "contratado", "potential": 74, "growth_rate": 0.0, "moral": 75, "injury_proneness": 20, "recovery_time": 1.2, "attributes": {"pace": 60, "passing": 76, "dribbling": 68, "shooting": 65, "defending": 72, "tackling": 74, "aerial": 64, "physical": 68, "stamina": 70, "composure": 77, "positioning": 73, "reflexes": 0, "handling": 0, "distribution": 0}},
        {"name": "Matheus Henrique", "age": 28, "nationality": "Brasil", "position": "CM", "overall": 77, "market_value": 7_000_000, "salary": 500_000, "contract_end": "2027-12-31", "status": "contratado", "potential": 77, "growth_rate": 0.0, "moral": 80, "injury_proneness": 12, "recovery_time": 1.0, "attributes": {"pace": 74, "passing": 77, "dribbling": 76, "shooting": 68, "defending": 72, "tackling": 73, "aerial": 58, "physical": 75, "stamina": 86, "composure": 78, "positioning": 76, "reflexes": 0, "handling": 0, "distribution": 0}},
        {"name": "Matheus Pereira", "age": 30, "nationality": "Brasil", "position": "CAM", "overall": 80, "market_value": 9_000_000, "salary": 800_000, "contract_end": "2027-12-31", "status": "contratado", "potential": 80, "growth_rate": 0.0, "moral": 84, "injury_proneness": 14, "recovery_time": 1.0, "attributes": {"pace": 76, "passing": 83, "dribbling": 84, "shooting": 76, "defending": 45, "tackling": 44, "aerial": 55, "physical": 68, "stamina": 78, "composure": 82, "positioning": 79, "reflexes": 0, "handling": 0, "distribution": 0}},
        {"name": "Romero Lucas", "age": 32, "nationality": "Argentina", "position": "CDM", "overall": 75, "market_value": 2_000_000, "salary": 300_000, "contract_end": "2026-12-31", "status": "contratado", "potential": 75, "growth_rate": 0.0, "moral": 82, "injury_proneness": 10, "recovery_time": 1.0, "attributes": {"pace": 71, "passing": 74, "dribbling": 70, "shooting": 58, "defending": 76, "tackling": 79, "aerial": 60, "physical": 77, "stamina": 87, "composure": 77, "positioning": 76, "reflexes": 0, "handling": 0, "distribution": 0}},
        {"name": "Arroyo Keny", "age": 20, "nationality": "Equador", "position": "LW", "overall": 71, "market_value": 2_200_000, "salary": 110_000, "contract_end": "2029-12-31", "status": "contratado", "potential": 80, "growth_rate": 3.0, "moral": 78, "injury_proneness": 10, "recovery_time": 1.0, "attributes": {"pace": 84, "passing": 66, "dribbling": 75, "shooting": 68, "defending": 35, "tackling": 32, "aerial": 52, "physical": 67, "stamina": 75, "composure": 68, "positioning": 70, "reflexes": 0, "handling": 0, "distribution": 0}},
        {"name": "Bruno Rodrigues", "age": 29, "nationality": "Brasil", "position": "LW", "overall": 76, "market_value": 4_500_000, "salary": 400_000, "contract_end": "2027-12-31", "status": "contratado", "potential": 76, "growth_rate": 0.0, "moral": 77, "injury_proneness": 16, "recovery_time": 1.0, "attributes": {"pace": 83, "passing": 71, "dribbling": 78, "shooting": 74, "defending": 42, "tackling": 39, "aerial": 60, "physical": 71, "stamina": 79, "composure": 74, "positioning": 75, "reflexes": 0, "handling": 0, "distribution": 0}},
        {"name": "Kaio Jorge", "age": 24, "nationality": "Brasil", "position": "ST", "overall": 76, "market_value": 8_000_000, "salary": 500_000, "contract_end": "2028-12-31", "status": "contratado", "potential": 81, "growth_rate": 2.0, "moral": 82, "injury_proneness": 14, "recovery_time": 1.0, "attributes": {"pace": 76, "passing": 72, "dribbling": 75, "shooting": 77, "defending": 38, "tackling": 35, "aerial": 70, "physical": 73, "stamina": 78, "composure": 77, "positioning": 78, "reflexes": 0, "handling": 0, "distribution": 0}},
        {"name": "Kenji", "age": 20, "nationality": "Brasil", "position": "CAM", "overall": 68, "market_value": 700_000, "salary": 60_000, "contract_end": "2029-12-31", "status": "contratado", "potential": 77, "growth_rate": 3.0, "moral": 75, "injury_proneness": 10, "recovery_time": 1.0, "attributes": {"pace": 75, "passing": 68, "dribbling": 72, "shooting": 65, "defending": 34, "tackling": 30, "aerial": 50, "physical": 64, "stamina": 72, "composure": 65, "positioning": 67, "reflexes": 0, "handling": 0, "distribution": 0}},
        {"name": "Silva Lélis Rayan", "age": 19, "nationality": "Brasil", "position": "ST", "overall": 70, "market_value": 1_500_000, "salary": 80_000, "contract_end": "2029-12-31", "status": "contratado", "potential": 81, "growth_rate": 4.0, "moral": 76, "injury_proneness": 10, "recovery_time": 1.0, "attributes": {"pace": 81, "passing": 60, "dribbling": 70, "shooting": 71, "defending": 30, "tackling": 28, "aerial": 68, "physical": 72, "stamina": 74, "composure": 66, "positioning": 71, "reflexes": 0, "handling": 0, "distribution": 0}},
        {"name": "Sinisterra Luis", "age": 27, "nationality": "Colômbia", "position": "RW", "overall": 78, "market_value": 9_500_000, "salary": 700_000, "contract_end": "2028-12-31", "status": "contratado", "potential": 79, "growth_rate": 1.0, "moral": 80, "injury_proneness": 22, "recovery_time": 1.2, "attributes": {"pace": 86, "passing": 73, "dribbling": 82, "shooting": 76, "defending": 40, "tackling": 36, "aerial": 55, "physical": 70, "stamina": 76, "composure": 78, "positioning": 77, "reflexes": 0, "handling": 0, "distribution": 0}},
        {"name": "Villarreal Neyser", "age": 21, "nationality": "Colômbia", "position": "RW", "overall": 69, "market_value": 900_000, "salary": 75_000, "contract_end": "2029-12-31", "status": "contratado", "potential": 76, "growth_rate": 3.0, "moral": 75, "injury_proneness": 10, "recovery_time": 1.0, "attributes": {"pace": 82, "passing": 64, "dribbling": 73, "shooting": 66, "defending": 32, "tackling": 30, "aerial": 53, "physical": 67, "stamina": 73, "composure": 66, "positioning": 68, "reflexes": 0, "handling": 0, "distribution": 0}},
        {"name": "Wanderson", "age": 31, "nationality": "Brasil", "position": "LW", "overall": 76, "market_value": 3_000_000, "salary": 350_000, "contract_end": "2026-12-31", "status": "contratado", "potential": 76, "growth_rate": 0.0, "moral": 76, "injury_proneness": 18, "recovery_time": 1.0, "attributes": {"pace": 84, "passing": 72, "dribbling": 79, "shooting": 73, "defending": 41, "tackling": 38, "aerial": 52, "physical": 71, "stamina": 77, "composure": 75, "positioning": 75, "reflexes": 0, "handling": 0, "distribution": 0}},
    ]

    starter_ids = []
    bench_ids = []
    for player_data in CRUZEIRO_PLAYERS:
        player = await Player.find_one(Player.name == player_data["name"], Player.team_id == str(cruzeiro.id))
        if not player:
            moral_value = float(player_data["moral"]) / 10.0
            injury_value = min(int(player_data["injury_proneness"]), 20)
            player = Player(
                name=player_data["name"],
                age=player_data["age"],
                nationality=player_data["nationality"],
                position=Position(player_data["position"]),
                team_id=str(cruzeiro.id),
                attributes=PlayerAttributes(**player_data["attributes"]),
                injury_proneness=injury_value,
                recovery_time=player_data["recovery_time"],
                is_captain=False,
                moral=moral_value,
                overall=float(player_data["overall"]),
                market_value=int(player_data["market_value"]),
                contract_end=datetime.strptime(player_data["contract_end"], "%Y-%m-%d"),
                status=player_data["status"],
                salary=int(player_data["salary"]),
                potential=int(player_data["potential"]),
                growth_rate=float(player_data["growth_rate"]),
            )
            await player.insert()

        if player.name in starters:
            starter_ids.append(str(player.id))
        elif player.name in bench:
            bench_ids.append(str(player.id))

    cruzeiro.starter_ids = list(dict.fromkeys(starter_ids))
    cruzeiro.bench_ids = list(dict.fromkeys(bench_ids))
    await cruzeiro.replace()
    print(f"Cruzeiro: {len(cruzeiro.starter_ids)} titulares + {len(cruzeiro.bench_ids)} reservas")


if __name__ == "__main__":
    asyncio.run(seed())
    asyncio.run(seed_atletico())
    asyncio.run(seed_extra_bench())
    asyncio.run(seed_aerial_threat())
    asyncio.run(seed_cruzeiro())
