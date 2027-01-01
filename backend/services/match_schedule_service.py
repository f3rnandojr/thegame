"""Sorteio dos dias de jogo de cada rodada (qui-seg), balanceando o total de
partidas de todas as ligas do save. Nao mexe em motor de partida, mercado,
regra de treinadores nem ordem das rodadas -- so redistribui scheduled_date
dentro da semana de cada rodada (o "round_date" gerado por generate_calendar
continua sendo o dia 0 / quinta-feira de referencia)."""

from __future__ import annotations

import random
from datetime import datetime, timedelta

from bson import ObjectId
from beanie.operators import In

from models.league import League
from models.team import Team

# Offsets (em dias) a partir do round_date ("quinta"), na ordem qui/sex/sab/dom/seg.
MATCH_DAY_OFFSETS = [0, 1, 2, 3, 4]
MATCH_DAY_LABELS = {0: "quinta", 1: "sexta", 2: "sabado", 3: "domingo", 4: "segunda"}

MAX_MATCHES_PER_DAY = 10
TARGET_MATCHES_PER_DAY = 5  # 25 jogos / 5 dias no save de referencia (5 ligas x 10 times)

CHAMPIONS_DAY_OFFSETS = [1, 2]        # sexta ou sabado
EUROPA_CONFERENCE_DAY_OFFSETS = [3, 4]  # domingo ou segunda


def _allowed_offsets_for_match(home: Team | None, away: Team | None) -> list[int]:
    """Regra 3 (prioridade sobre o sorteio): Champions -> sex/sab; Europa/Conference
    -> dom/seg. Se os dois clubes da partida tiverem competicoes diferentes,
    Champions tem prioridade."""
    comps = {
        (home.european_competition if home else "") or "",
        (away.european_competition if away else "") or "",
    }
    comps.discard("")
    if "champions" in comps:
        return list(CHAMPIONS_DAY_OFFSETS)
    if comps & {"europa", "conference"}:
        return list(EUROPA_CONFERENCE_DAY_OFFSETS)
    return list(MATCH_DAY_OFFSETS)


async def assign_round_match_days(
    leagues: list[League],
    round_number: int,
    world_id: str,
    rng: random.Random | None = None,
) -> int:
    """Sorteia os dias (qui-seg) das partidas de `round_number` em todas as
    `leagues` informadas (pensado para ser chamado com todas as ligas de um
    save, para balancear o total entre elas). Grava scheduled_date em cada
    LeagueMatch e persiste a liga. Retorna quantas partidas foram distribuidas."""
    rng = rng or random.Random()

    entries = []  # (league, round_item, match)
    base_date_by_league: dict[str, datetime] = {}
    for league in leagues:
        round_item = next((r for r in league.rounds if r.round_number == round_number), None)
        if not round_item or not round_item.matches:
            continue
        base_date = min(m.scheduled_date for m in round_item.matches)
        base_date_by_league[str(league.id)] = base_date
        for match in round_item.matches:
            entries.append((league, round_item, match))

    if not entries:
        return 0

    team_ids = {tid for _, _, m in entries for tid in (m.home_team_id, m.away_team_id)}
    teams = await Team.find(
        Team.world_id == world_id, In(Team.id, [ObjectId(tid) for tid in team_ids]),
    ).to_list()
    teams_by_id = {str(team.id): team for team in teams}

    rng.shuffle(entries)
    day_counts = {offset: 0 for offset in MATCH_DAY_OFFSETS}

    def pick_day(allowed: list[int]) -> int:
        under_cap = [d for d in allowed if day_counts[d] < MAX_MATCHES_PER_DAY]
        pool = under_cap or allowed
        min_count = min(day_counts[d] for d in pool)
        best = [d for d in pool if day_counts[d] == min_count]
        return rng.choice(best)

    touched_leagues = set()
    for league, round_item, match in entries:
        home = teams_by_id.get(match.home_team_id)
        away = teams_by_id.get(match.away_team_id)
        allowed = _allowed_offsets_for_match(home, away)
        offset = pick_day(allowed)
        day_counts[offset] += 1
        base_date = base_date_by_league[str(league.id)]
        match.scheduled_date = base_date + timedelta(days=offset)
        touched_leagues.add(id(league))

    for league in leagues:
        if id(league) in touched_leagues:
            await league.replace()

    return len(entries)


async def redistribute_world_round(world_id: str, season: str, round_number: int, rng: random.Random | None = None) -> int:
    leagues = await League.find(League.world_id == world_id, League.season == season).to_list()
    return await assign_round_match_days(leagues, round_number, world_id, rng)


async def redistribute_unplayed_rounds(world_id: str, season: str, rng: random.Random | None = None) -> dict[int, int]:
    """Aplica o sorteio em todas as rodadas de `world_id`/`season` que ainda
    nao tem nenhuma partida jogada (usado na migracao do save atual - regra 6)."""
    leagues = await League.find(League.world_id == world_id, League.season == season).to_list()
    round_numbers = sorted({r.round_number for league in leagues for r in league.rounds})
    applied: dict[int, int] = {}
    for round_number in round_numbers:
        round_leagues = [
            league for league in leagues
            if any(
                r.round_number == round_number and not any(m.played for m in r.matches)
                for r in league.rounds
            )
        ]
        if not round_leagues:
            continue
        count = await assign_round_match_days(round_leagues, round_number, world_id, rng)
        if count:
            applied[round_number] = count
    return applied
