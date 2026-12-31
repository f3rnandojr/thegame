from beanie import Document, Insert, Replace, Save, SaveChanges, Update, before_event

# "baseline": snapshot-arquivo do Brasil. "europe_baseline": mundo-fonte das 5
# ligas europeias, reconstruido do zero por scripts/build_europe_baseline.py.
# Nenhum dos dois recebe simulacao, TV ou fechamento mensal — so leitura/clone.
PROTECTED_WORLD_IDS = {"baseline", "europe_baseline"}


class WorldDocument(Document):
    """Beanie document whose baseline world is immutable to normal game writes."""

    @before_event(Insert, Replace, Save, SaveChanges, Update)
    async def reject_baseline_write(self):
        if getattr(self, "world_id", None) in PROTECTED_WORLD_IDS:
            raise ValueError("Documentos baseline sao somente leitura.")
