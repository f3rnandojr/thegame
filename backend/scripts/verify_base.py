"""Read-only integrity report for a versioned base snapshot."""

from __future__ import annotations

import argparse
import sys

from base_snapshot import broken_references, latest_snapshot, load_snapshot, snapshot_path


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", nargs="?", help="Versão, por exemplo v20261224T120000Z; padrão: mais recente")
    args = parser.parse_args()
    path = latest_snapshot() if not args.version else snapshot_path(args.version)
    data = load_snapshot(path)
    teams_by_id = {str(team["_id"]): team for team in data["teams"]}
    coaches_by_id = {str(coach["_id"]): coach for coach in data["coaches"]}
    players_by_team: dict[str, list[dict]] = {}
    for player in data["players"]:
        if player.get("team_id"):
            players_by_team.setdefault(str(player["team_id"]), []).append(player)

    print(f"Snapshot: {path.name}")
    for collection in ("teams", "players", "coaches", "stadiums", "leagues"):
        print(f"{collection}: {len(data.get(collection, []))}")

    groups: dict[tuple[str, str], list[dict]] = {}
    for team in data["teams"]:
        country = team.get("country") or "sem país"
        division = team.get("division")
        series = f"Série {division}" if division is not None else "sem série"
        groups.setdefault((country, series), []).append(team)

    print("\nTimes por série; elenco e treinador:")
    for (country, series), teams in sorted(groups.items()):
        print(f"\n{country} — {series}: {len(teams)} time(s)")
        for team in sorted(teams, key=lambda value: value.get("name", "")):
            team_id = str(team["_id"])
            coach = coaches_by_id.get(str(team.get("coach_id")))
            coach_name = coach.get("name", "(sem nome)") if coach else "(referência ausente)"
            roster = sorted(players_by_team.get(team_id, []), key=lambda value: value.get("name", ""))
            roster_names = [
                f"{player.get('name', '(sem nome)')}{' [LESIONADO]' if player.get('is_injured') else ''}"
                for player in roster
            ]
            print(f"  {team.get('name', team_id)} | treinador: {coach_name} | jogadores: {len(roster)}")
            print(f"    {', '.join(roster_names) if roster_names else '(nenhum jogador associado)'}")

    injured = [player for player in data["players"] if player.get("is_injured") or player.get("current_injury")]
    print(f"\nLesionados: {len(injured)}")
    for player in sorted(injured, key=lambda value: value.get("name", "")):
        team = teams_by_id.get(str(player.get("team_id")))
        injury = player.get("current_injury")
        injury_type = injury.get("type") if isinstance(injury, dict) else None
        print(
            f"  {player.get('name', '(sem nome)')} | {team.get('name') if team else 'sem time'}"
            f" | lesão: {injury_type or 'não informada'}"
            f" | rodadas restantes: {player.get('injury_rounds_left', 0)}"
        )

    unassigned = [player for player in data["players"] if not player.get("team_id")]
    print(f"\nJogadores sem time: {len(unassigned)}")
    for player in sorted(unassigned, key=lambda value: value.get("name", "")):
        print(f"  {player.get('name', '(sem nome)')} | status: {player.get('status', 'não informado')}")

    issues = broken_references(data)
    broken = [issue for issue in issues if "não verificadas:" not in issue]
    unverified = [issue for issue in issues if "não verificadas:" in issue]
    print(f"\nReferências quebradas: {len(broken)}")
    for issue in broken:
        print(f"  ERRO: {issue}")
    for issue in unverified:
        print(f"  INFO: {issue}")
    if not issues:
        print("  Nenhuma.")
    return 1 if broken else 0


if __name__ == "__main__":
    raise SystemExit(main())
