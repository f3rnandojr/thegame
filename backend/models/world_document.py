from beanie import Document, Insert, Replace, Save, SaveChanges, Update, before_event


class WorldDocument(Document):
    """Beanie document whose baseline world is immutable to normal game writes."""

    @before_event(Insert, Replace, Save, SaveChanges, Update)
    async def reject_baseline_write(self):
        if getattr(self, "world_id", None) == "baseline":
            raise ValueError("Documentos baseline sao somente leitura.")
