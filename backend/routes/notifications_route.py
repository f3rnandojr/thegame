from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from models.notification import Notification
from models.team import Team
from models.transfer_proposal import TransferProposal
from services.transfer_service import TransferService
from services.world_scope import get_in_world


router = APIRouter(tags=["notifications"])


class RespondNotificationRequest(BaseModel):
    action: str


def serialize_notification(notification: Notification) -> dict:
    data = notification.dict()
    data["_id"] = str(notification.id)
    data["id"] = str(notification.id)
    data["created_at"] = notification.created_at.isoformat()
    data["updated_at"] = notification.updated_at.isoformat()
    return data


async def expire_pending_notifications(team_id: str, current_round: int, world_id: str):
    notifications = await Notification.find(
        Notification.team_id == team_id,
        Notification.status == "PENDING",
        Notification.world_id == world_id,
    ).to_list()
    for notification in notifications:
        if notification.expires_at_round < current_round:
            notification.status = "EXPIRED"
            notification.updated_at = datetime.utcnow()
            await notification.replace()


async def sync_pending_transfer_offers(team_id: str, current_round: int, world_id: str):
    proposals = await TransferProposal.find({
        "status": {"$in": ["pending", "awaiting_user_review"]},
        "$or": [
            {"from_team_id": team_id},
            {"to_team_id": team_id},
        ],
        "world_id": world_id,
    }).to_list()

    for proposal in proposals:
        await TransferService._create_pending_offer_notifications(proposal, current_round)


@router.get("/")
async def list_notifications(team_id: str, current_round: int = 1, world_id: str = "legacy"):
    await expire_pending_notifications(team_id, current_round, world_id)
    await sync_pending_transfer_offers(team_id, current_round, world_id)
    notifications = await Notification.find(Notification.team_id == team_id, Notification.world_id == world_id).sort("-created_at").to_list()
    return [serialize_notification(notification) for notification in notifications]


@router.post("/{notification_id}/respond")
async def respond_notification(notification_id: str, req: RespondNotificationRequest, world_id: str = "legacy"):
    action = req.action.upper()
    if action not in ("ACCEPT", "REJECT"):
        raise HTTPException(400, "Acao invalida")

    notification = await get_in_world(Notification, notification_id, world_id)
    if not notification:
        raise HTTPException(404, "Notificacao nao encontrada")
    if notification.status != "PENDING":
        raise HTTPException(400, "Notificacao ja respondida ou expirada")

    payload = notification.payload or {}
    message = "Notificacao atualizada"
    if (
        notification.type == "transfer_offer"
        and payload.get("offer_type") == "loan"
        and payload.get("viewer_side") == "seller"
        and payload.get("proposal_id")
    ):
        proposal = await get_in_world(TransferProposal, payload["proposal_id"], world_id)
        if not proposal:
            raise HTTPException(404, "Proposta nao encontrada")
        result_status, message = await TransferService.apply_user_loan_decision(proposal, action)
        proposal.status = result_status
        proposal.updated_at = datetime.utcnow()
        await proposal.replace()
        notification.status = "ACCEPTED" if result_status == "accepted" else "REJECTED"
    else:
        notification.status = "REJECTED" if action == "REJECT" else "ACCEPTED"

    notification.content = message if notification.type == "transfer_offer" else notification.content
    notification.updated_at = datetime.utcnow()
    await notification.replace()
    return {"status": "SUCCESS", "message": message}
