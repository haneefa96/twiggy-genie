"""Secure shared group-order endpoints built on existing carts and policies."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.database.models import GroupContribution, GroupParticipant
from backend.dependencies import get_current_user_from_header, get_db
from backend.services.group_order_service import GroupOrderService
from backend.services.commerce_service import OrderService


router = APIRouter(prefix="/api/groups", tags=["groups"])


@router.post("")
def create_group(
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db),
):
    group = GroupOrderService.create(db, current_user.id)
    return {
        "id": group.id,
        "invite_token": group.invite_token,
        "expires_at": group.expires_at.isoformat(),
        "status": group.status,
    }


@router.post("/join")
def join_group(
    payload: dict,
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db),
):
    try:
        group = GroupOrderService.join(db, payload.get("invite_token", ""), current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return {"id": group.id, "status": group.status}


@router.get("/{group_id}")
def get_group(
    group_id: str,
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db),
):
    group = GroupOrderService.get(db, group_id)
    if not group:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Group order not found")
    participant = db.query(GroupParticipant).filter(
        GroupParticipant.group_id == group.id,
        GroupParticipant.user_id == current_user.id,
    ).first()
    if not participant:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a group participant")
    contributions = db.query(GroupContribution).filter(
        GroupContribution.group_id == group.id
    ).all()
    participants = db.query(GroupParticipant).filter(
        GroupParticipant.group_id == group.id
    ).all()
    return {
        "id": group.id,
        "host_user_id": group.host_user_id,
        "status": group.status,
        "expires_at": group.expires_at.isoformat(),
        "participants": [item.user_id for item in participants],
        "contributions": [
            {
                "dish_id": item.dish_id,
                "participant_user_id": item.participant_user_id,
                "quantity": item.quantity,
            }
            for item in contributions
        ],
    }


@router.post("/{group_id}/contributions")
def add_group_contribution(
    group_id: str,
    payload: dict,
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db),
):
    try:
        return GroupOrderService.add_contribution(
            db,
            group_id,
            current_user.id,
            payload.get("dish_id", ""),
            int(payload.get("quantity", 1)),
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.delete("/{group_id}/contributions/{dish_id}")
def remove_group_contribution(
    group_id: str,
    dish_id: str,
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db),
):
    try:
        GroupOrderService.delete_contribution(db, group_id, current_user.id, dish_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return {"removed": True}


@router.post("/{group_id}/preview")
def preview_group(
    group_id: str,
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db),
):
    try:
        return GroupOrderService.preview(db, group_id, current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/{group_id}/checkout")
def checkout_group(
    group_id: str,
    payload: dict,
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db),
):
    try:
        preview = GroupOrderService.preview(db, group_id, current_user.id)
        if not preview["can_proceed"]:
            raise ValueError("Group order failed participant policy checks")
        preview_id = preview["preview_id"]
        order = OrderService.place_order(
            db,
            preview_id,
            current_user.id,
            payload.get("idempotency_key"),
        )
        group = GroupOrderService.get(db, group_id)
        group.status = "CHECKOUT_PENDING"
        db.commit()
        return {
            "id": order.id,
            "status": order.status,
            "total_paise": order.total_paise,
        }
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
