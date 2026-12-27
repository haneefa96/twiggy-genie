"""Shared group-order operations built on the existing cart and Policy Kernel."""
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..config import RLS_AUTH_ENABLED
from ..database.models import (
    Cart,
    CartItem,
    Dish,
    GroupContribution,
    GroupOrder,
    GroupParticipant,
    UserProfile,
)
from ..policies.kernel import (
    ALLERGEN_CONFLICT,
    ALLERGEN_UNKNOWN,
    check_diet_compatibility,
    get_allergen_safety_status,
    check_jain_compatibility,
)
from .commerce_service import CartService, OrderService


class GroupOrderService:
    @staticmethod
    def create(db: Session, host_user_id: str) -> GroupOrder:
        cart = CartService.create_cart(db, host_user_id)
        group = GroupOrder(
            host_user_id=host_user_id,
            cart_id=cart.id,
            invite_token=secrets.token_urlsafe(32),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            status="OPEN",
        )
        db.add(group)
        db.flush()
        db.add(GroupParticipant(group_id=group.id, user_id=host_user_id))
        db.commit()
        db.refresh(group)
        return group

    @staticmethod
    def get(db: Session, group_id: str) -> GroupOrder | None:
        return db.query(GroupOrder).filter(GroupOrder.id == group_id).first()

    @staticmethod
    def get_by_invite(db: Session, invite_token: str) -> GroupOrder | None:
        return db.query(GroupOrder).filter(
            GroupOrder.invite_token == invite_token
        ).first()

    @staticmethod
    def require_open(db: Session, group: GroupOrder) -> None:
        expires_at = group.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= datetime.now(timezone.utc):
            raise ValueError("Group invitation has expired")
        if group.status != "OPEN":
            raise ValueError("Group order is no longer open")

    @staticmethod
    def join(db: Session, invite_token: str, user_id: str) -> GroupOrder:
        if RLS_AUTH_ENABLED:
            if db.info.get("rls_user_id") != user_id:
                raise RuntimeError("Group join identity does not match the authenticated session")
            group_id = db.execute(
                text(
                    "SELECT public.join_group_by_invite("
                    ":invite_token, :participant_id"
                    ")"
                ),
                {
                    "invite_token": invite_token,
                    "participant_id": str(uuid4()),
                },
            ).scalar()
            if not group_id:
                raise ValueError("Invalid or expired group invitation")
            db.commit()
            group = GroupOrderService.get(db, group_id)
            if not group:
                raise ValueError("Group order is not accessible")
            return group

        group = GroupOrderService.get_by_invite(db, invite_token)
        if not group:
            raise ValueError("Invalid group invitation")
        GroupOrderService.require_open(db, group)
        existing = db.query(GroupParticipant).filter(
            GroupParticipant.group_id == group.id,
            GroupParticipant.user_id == user_id,
        ).first()
        if not existing:
            db.add(GroupParticipant(group_id=group.id, user_id=user_id))
            db.commit()
            db.refresh(group)
        return group

    @staticmethod
    def require_participant(db: Session, group: GroupOrder, user_id: str) -> GroupParticipant:
        participant = db.query(GroupParticipant).filter(
            GroupParticipant.group_id == group.id,
            GroupParticipant.user_id == user_id,
        ).first()
        if not participant:
            raise ValueError("User is not a participant in this group")
        return participant

    @staticmethod
    def sync_cart(db: Session, group: GroupOrder) -> None:
        cart = db.query(Cart).filter(Cart.id == group.cart_id).first()
        if not cart:
            raise ValueError("Group cart not found")
        db.query(CartItem).filter(CartItem.cart_id == cart.id).delete(synchronize_session=False)
        cart.restaurant_id = None

        aggregated: dict[str, int] = {}
        contributions = db.query(GroupContribution).filter(
            GroupContribution.group_id == group.id
        ).all()
        for contribution in contributions:
            aggregated[contribution.dish_id] = aggregated.get(contribution.dish_id, 0) + contribution.quantity

        for dish_id, quantity in aggregated.items():
            dish = db.query(Dish).filter(Dish.id == dish_id).first()
            if not dish:
                continue
            if cart.restaurant_id and cart.restaurant_id != dish.restaurant_id:
                raise ValueError("A group cart must contain dishes from one restaurant")
            cart.restaurant_id = dish.restaurant_id
            db.add(CartItem(
                cart_id=cart.id,
                dish_id=dish_id,
                quantity=quantity,
                unit_price_paise=dish.price * 100,
            ))
        cart.version += 1
        db.commit()

    @staticmethod
    def add_contribution(db: Session, group_id: str, user_id: str, dish_id: str, quantity: int) -> dict:
        group = GroupOrderService.get(db, group_id)
        if not group:
            raise ValueError("Group order not found")
        GroupOrderService.require_open(db, group)
        GroupOrderService.require_participant(db, group, user_id)
        if quantity < 1 or quantity > 100:
            raise ValueError("Contribution quantity must be between 1 and 100")
        dish = db.query(Dish).filter(Dish.id == dish_id).first()
        if not dish:
            raise ValueError("Dish not found")
        contribution = db.query(GroupContribution).filter(
            GroupContribution.group_id == group.id,
            GroupContribution.participant_user_id == user_id,
            GroupContribution.dish_id == dish_id,
        ).first()
        if contribution:
            contribution.quantity = quantity
        else:
            db.add(GroupContribution(
                group_id=group.id,
                participant_user_id=user_id,
                dish_id=dish_id,
                quantity=quantity,
            ))
        db.commit()
        GroupOrderService.sync_cart(db, group)
        return {"dish_id": dish_id, "quantity": quantity}

    @staticmethod
    def delete_contribution(db: Session, group_id: str, user_id: str, dish_id: str) -> None:
        group = GroupOrderService.get(db, group_id)
        if not group:
            raise ValueError("Group order not found")
        GroupOrderService.require_open(db, group)
        contribution = db.query(GroupContribution).filter(
            GroupContribution.group_id == group.id,
            GroupContribution.participant_user_id == user_id,
            GroupContribution.dish_id == dish_id,
        ).first()
        if not contribution:
            raise ValueError("Contribution not found")
        db.delete(contribution)
        db.commit()
        GroupOrderService.sync_cart(db, group)

    @staticmethod
    def validate_participants(db: Session, group: GroupOrder) -> list[str]:
        issues: list[str] = []
        participants = db.query(GroupParticipant).filter(
            GroupParticipant.group_id == group.id
        ).all()
        contributions = db.query(GroupContribution).filter(
            GroupContribution.group_id == group.id
        ).all()
        for participant in participants:
            profile = db.query(UserProfile).filter(
                UserProfile.user_id == participant.user_id
            ).first()
            if not profile:
                issues.append("A participant profile is unavailable")
                continue
            own_dishes = [
                contribution for contribution in contributions
                if contribution.participant_user_id == participant.user_id
            ]
            for contribution in own_dishes:
                dish = db.query(Dish).filter(Dish.id == contribution.dish_id).first()
                if not dish:
                    issues.append("A contributed dish is unavailable")
                    continue
                if not check_diet_compatibility(profile.diet, dish.veg_type):
                    issues.append(f"Dish {dish.name} conflicts with participant diet")
                if profile.diet == "jain" and not check_jain_compatibility(dish.jain_friendly, dish.veg_type):
                    issues.append(f"Dish {dish.name} is not confirmed Jain-friendly")
                status = get_allergen_safety_status(profile.allergens, dish.allergens)
                if status in {ALLERGEN_CONFLICT, ALLERGEN_UNKNOWN}:
                    issues.append(f"Dish {dish.name} is unsafe or unknown for a participant allergen")
        return issues

    @staticmethod
    def preview(db: Session, group_id: str, host_user_id: str) -> dict:
        group = GroupOrderService.get(db, group_id)
        if not group:
            raise ValueError("Group order not found")
        if group.host_user_id != host_user_id:
            raise ValueError("Only the host can preview or check out a group order")
        GroupOrderService.require_open(db, group)
        cart = db.query(Cart).filter(Cart.id == group.cart_id).first()
        if not cart or not cart.items:
            raise ValueError("Group cart is empty")
        preview = OrderService.preview_order(db, cart.id, host_user_id)
        participant_issues = GroupOrderService.validate_participants(db, group)
        return {
            "group_id": group.id,
            "preview_id": preview.id,
            "total_paise": preview.total_paise,
            "can_proceed": preview and preview.budget_ok and preview.diet_ok and not participant_issues,
            "participant_issues": participant_issues,
        }
