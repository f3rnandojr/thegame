"""Helpers for checking document ownership in an isolated career world."""

from bson import ObjectId


async def get_in_world(model, document_id: str, world_id: str):
    if not document_id:
        return None
    try:
        object_id = ObjectId(str(document_id))
        document = await model.get(object_id)
    except Exception:
        return None
    return document if document and getattr(document, "world_id", "legacy") == world_id else None
