"""Cache de elenco/tecnicos usado pelo avanco de dia para evitar releituras
individuais de Player/Team/Coach a cada partida simulada pela CPU.

Carrega os times (e, a partir deles, jogadores e tecnicos) de uma liga em
lote (poucas consultas com $in), mantem tudo em memoria durante o
processamento do dia e so grava no banco uma vez (bulk write) quando
flush() e chamado - antes de qualquer fase que precise ler o estado
atualizado direto do banco (ex.: mercado)."""

from bson import ObjectId
from beanie import BulkWriter

from models.team import Team
from models.player import Player
from models.coach import Coach


class MatchDayCache:
    def __init__(self, world_id: str):
        self.world_id = world_id
        self.teams: dict[str, Team] = {}
        self.players: dict[str, Player] = {}
        self.coaches: dict[str, Coach] = {}
        self.dirty_team_ids: set[str] = set()
        self.dirty_player_ids: set[str] = set()

    async def load_for_leagues(self, leagues: list) -> None:
        team_ids: set[str] = set()
        for league in leagues:
            for round_item in league.rounds:
                for m in round_item.matches:
                    team_ids.add(m.home_team_id)
                    team_ids.add(m.away_team_id)
        await self._load_teams(team_ids)

    async def ensure_teams(self, team_ids: list[str]) -> None:
        missing = [tid for tid in team_ids if tid and str(tid) not in self.teams]
        if missing:
            await self._load_teams(missing)

    async def _load_teams(self, team_ids) -> None:
        object_ids = []
        for tid in team_ids:
            if not tid or str(tid) in self.teams:
                continue
            try:
                object_ids.append(ObjectId(str(tid)))
            except Exception:
                continue
        if not object_ids:
            return
        teams = await Team.find({"_id": {"$in": object_ids}}).to_list()
        player_ids: set[str] = set()
        coach_ids: set[str] = set()
        for t in teams:
            if t.world_id != self.world_id:
                continue
            self.teams[str(t.id)] = t
            player_ids.update(t.starter_ids or [])
            player_ids.update(t.bench_ids or [])
            if t.coach_id:
                coach_ids.add(str(t.coach_id))

        new_player_ids = [pid for pid in player_ids if pid not in self.players]
        if new_player_ids:
            p_object_ids = []
            for pid in new_player_ids:
                try:
                    p_object_ids.append(ObjectId(str(pid)))
                except Exception:
                    continue
            if p_object_ids:
                players = await Player.find({"_id": {"$in": p_object_ids}}).to_list()
                for p in players:
                    if p.world_id == self.world_id:
                        self.players[str(p.id)] = p

        new_coach_ids = [cid for cid in coach_ids if cid not in self.coaches]
        if new_coach_ids:
            c_object_ids = []
            for cid in new_coach_ids:
                try:
                    c_object_ids.append(ObjectId(str(cid)))
                except Exception:
                    continue
            if c_object_ids:
                coaches = await Coach.find({"_id": {"$in": c_object_ids}}).to_list()
                for c in coaches:
                    if c.world_id == self.world_id:
                        self.coaches[str(c.id)] = c

    def mark_team_dirty(self, team_id) -> None:
        self.dirty_team_ids.add(str(team_id))

    def mark_player_dirty(self, player_id) -> None:
        self.dirty_player_ids.add(str(player_id))

    async def flush(self) -> None:
        """Grava em lote (um unico bulk_write por colecao) tudo que foi
        marcado como sujo e limpa os marcadores. Chamar antes de qualquer
        fase que leia Team/Player direto do banco (ex.: mercado)."""
        # Um BulkWriter por colecao: misturar Player e Team numa mesma
        # instancia falha ("All the operations should be for a same
        # collection name").
        if self.dirty_player_ids:
            async with BulkWriter() as bw:
                for pid in self.dirty_player_ids:
                    player = self.players.get(pid)
                    if player:
                        await player.replace(bulk_writer=bw)
        if self.dirty_team_ids:
            async with BulkWriter() as bw:
                for tid in self.dirty_team_ids:
                    team = self.teams.get(tid)
                    if team:
                        await team.replace(bulk_writer=bw)
        self.dirty_player_ids.clear()
        self.dirty_team_ids.clear()
