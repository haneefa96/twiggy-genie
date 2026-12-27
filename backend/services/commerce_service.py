"""
Commerce service - business logic for cart, orders, and approval flow.
"""
from sqlalchemy.orm import Session
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Dict, Any
import uuid

from ..database.models import (
    Cart, CartItem, OrderPreview, Order, CartSnapshot, OrderAudit,
    User, UserProfile, Restaurant, Dish
)
from ..config import BUDGET_OVER_REQUIRES_APPROVAL
from ..policies.kernel import (
    get_allergen_safety_status,
    check_diet_compatibility,
    check_jain_compatibility,
    validate_cart_for_order,
    create_order_preview as policy_create_order_preview,
    place_order as policy_place_order,
    approve_order as policy_approve_order,
    cancel_order as policy_cancel_order,
    get_utc_now,
    calculate_total_price,
    ALLERGEN_CONFLICT,
    ORDER_PENDING,
    ORDER_CONFIRMED,
    ORDER_PLACED,
    ORDER_CANCELLED,
    place_confirmed_order,
)


class CartService:
    """Service for cart operations."""

    @staticmethod
    def create_cart(db: Session, user_id: str) -> Cart:
        """Create a new empty cart for user."""
        cart = Cart(
            id=str(uuid.uuid4()),
            user_id=user_id,
            restaurant_id=None,
            version=1,
        )
        db.add(cart)
        db.commit()
        db.refresh(cart)
        return cart

    @staticmethod
    def get_cart(db: Session, cart_id: str) -> Optional[Cart]:
        """Get cart by ID."""
        return db.query(Cart).filter(Cart.id == cart_id).first()

    @staticmethod
    def add_item(db: Session, cart_id: str, dish_id: str, quantity: int) -> CartItem:
        """Add item to cart."""
        cart = db.query(Cart).filter(Cart.id == cart_id).first()
        if not cart:
            raise ValueError("Cart not found")

        dish = db.query(Dish).filter(Dish.id == dish_id).first()
        if not dish:
            raise ValueError("Dish not found")

        if cart.restaurant_id and cart.restaurant_id != dish.restaurant_id:
            raise ValueError(
                f"Cart already contains items from restaurant {cart.restaurant_id}. "
                f"Cannot add items from {dish.restaurant_id}. Clear the cart first."
            )

        # Update cart restaurant_id if first item
        if not cart.restaurant_id:
            cart.restaurant_id = dish.restaurant_id

        # Check if item already exists
        existing_item = db.query(CartItem).filter(
            CartItem.cart_id == cart_id,
            CartItem.dish_id == dish_id
        ).first()

        if existing_item:
            existing_item.quantity += quantity
            existing_item.updated_at = get_utc_now()
            cart.version += 1
            cart.updated_at = get_utc_now()
            db.commit()
            db.refresh(existing_item)
            return existing_item

        # Create new item
        unit_price_paise = dish.price * 100  # Price is in rupees
        item = CartItem(
            id=str(uuid.uuid4()),
            cart_id=cart_id,
            dish_id=dish_id,
            quantity=quantity,
            unit_price_paise=unit_price_paise,
        )
        db.add(item)

        # Update cart version and timestamp
        cart.version += 1
        cart.updated_at = get_utc_now()

        db.commit()
        db.refresh(cart)
        db.refresh(item)

        return item

    @staticmethod
    def update_item_quantity(db: Session, item_id: str, quantity: int) -> CartItem:
        """Update cart item quantity."""
        item = db.query(CartItem).filter(CartItem.id == item_id).first()
        if not item:
            raise ValueError("Cart item not found")

        if quantity < 1:
            raise ValueError("Quantity must be at least 1")

        item.quantity = quantity
        item.updated_at = get_utc_now()

        # Update cart version
        item.cart.version += 1
        item.cart.updated_at = get_utc_now()

        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def remove_item(db: Session, item_id: str) -> None:
        """Remove item from cart."""
        item = db.query(CartItem).filter(CartItem.id == item_id).first()
        if not item:
            raise ValueError("Cart item not found")

        cart = item.cart

        db.delete(item)
        db.flush()

        # Update cart version
        cart.version += 1
        cart.updated_at = get_utc_now()

        # If no items left, clear restaurant_id
        remaining_item = db.query(CartItem.id).filter(
            CartItem.cart_id == cart.id
        ).first()
        if not remaining_item:
            cart.restaurant_id = None

        db.commit()

    @staticmethod
    def clear_cart(db: Session, cart_id: str) -> None:
        """Clear all items from cart."""
        cart = db.query(Cart).filter(Cart.id == cart_id).first()
        if not cart:
            raise ValueError("Cart not found")

        for item in cart.items:
            db.delete(item)

        cart.items = []
        cart.restaurant_id = None
        cart.version += 1
        cart.updated_at = get_utc_now()

        db.commit()

    @staticmethod
    def get_cart_with_items(db: Session, cart_id: str) -> Dict[str, Any]:
        """Get cart with items and calculated totals."""
        cart = db.query(Cart).filter(Cart.id == cart_id).first()
        if not cart:
            raise ValueError("Cart not found")

        items = []
        total_paise = 0

        for item in cart.items:
            dish = db.query(Dish).filter(Dish.id == item.dish_id).first()
            item_total = item.quantity * item.unit_price_paise
            total_paise += item_total

            items.append({
                "item_id": item.id,
                "dish_id": item.dish_id,
                "dish_name": dish.name if dish else "Unknown",
                "quantity": item.quantity,
                "unit_price_paise": item.unit_price_paise,
                "total_paise": item_total,
            })

        return {
            "cart_id": cart.id,
            "restaurant_id": cart.restaurant_id,
            "version": cart.version,
            "items": items,
            "subtotal_paise": total_paise,
            "estimated_tax_paise": 0,  # Simplified: no tax
            "total_paise": total_paise,
        }


class OrderService:
    """Service for order operations."""

    @staticmethod
    def preview_order(db: Session, cart_id: str, user_id: str) -> OrderPreview:
        """Create order preview with validations."""
        cart = db.query(Cart).filter(Cart.id == cart_id, Cart.user_id == user_id).first()
        if not cart:
            raise ValueError("Cart not found or doesn't belong to user")

        user_profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
        if not user_profile:
            raise ValueError("User profile not found")

        return policy_create_order_preview(db, cart, user_profile)

    @staticmethod
    def get_preview(db: Session, preview_id: str, user_id: str) -> Optional[OrderPreview]:
        """Get order preview by ID."""
        return db.query(OrderPreview).filter(
            OrderPreview.id == preview_id
        ).first()

    @staticmethod
    def place_order(db: Session, preview_id: str, user_id: str, idempotency_key: Optional[str] = None) -> Order:
        """Place order from preview."""
        return policy_place_order(db, preview_id, user_id, idempotency_key)

    @staticmethod
    def approve_order(
        db: Session,
        order_id: str,
        user_id: str,
        acknowledged_total_paise: Optional[int] = None,
    ) -> Order:
        """Approve order (explicit consent)."""
        order = OrderService.get_order(db, order_id, user_id)
        if not order:
            raise ValueError("Order not found")
        if (
            order.total_paise > BUDGET_OVER_REQUIRES_APPROVAL * 100
            and acknowledged_total_paise != order.total_paise
        ):
            raise ValueError("Explicit acknowledgement of the exact high-value order total is required")
        order = policy_approve_order(db, order_id, user_id)
        order.status = ORDER_CONFIRMED
        db.commit()
        db.refresh(order)
        return order

    @staticmethod
    def place_confirmed_order(db: Session, order_id: str, user_id: str) -> Order:
        """Place an order after explicit approval."""
        return place_confirmed_order(db, order_id, user_id)

    @staticmethod
    def cancel_order(db: Session, order_id: str, user_id: str) -> Order:
        """Cancel order."""
        return policy_cancel_order(db, order_id, user_id)

    @staticmethod
    def advance_simulated_lifecycle(db: Session, order_id: str, user_id: str) -> Order:
        """Advance a placed order by one deterministic simulator state."""
        transitions = {
            ORDER_PLACED: "ACCEPTED",
            "ACCEPTED": "PREPARING",
            "PREPARING": "OUT_FOR_DELIVERY",
            "OUT_FOR_DELIVERY": "DELIVERED",
        }
        order = OrderService.get_order(db, order_id, user_id)
        if not order:
            raise ValueError("Order not found")
        next_status = transitions.get(order.status)
        if not next_status:
            raise ValueError("Order has no remaining simulated lifecycle transition")

        previous_status = order.status
        order.status = next_status
        order.updated_at = get_utc_now()
        db.add(OrderAudit(
            order_id=order.id,
            event_type="SIMULATED_STATUS",
            user_id=user_id,
            details={"from": previous_status, "to": next_status},
        ))
        db.commit()
        db.refresh(order)
        return order

    @staticmethod
    def get_order(db: Session, order_id: str, user_id: str) -> Optional[Order]:
        """Get order by ID."""
        return db.query(Order).filter(
            Order.id == order_id,
            Order.user_id == user_id
        ).first()

    @staticmethod
    def list_orders(db: Session, user_id: str, status: Optional[str] = None) -> List[Order]:
        """List user's orders."""
        query = db.query(Order).filter(Order.user_id == user_id)
        if status:
            query = query.filter(Order.status == status)
        return query.order_by(Order.created_at.desc()).all()

    @staticmethod
    def get_order_audit(db: Session, order_id: str) -> List[Dict[str, Any]]:
        """Get audit trail for order."""
        audits = db.query(OrderAudit).filter(
            OrderAudit.order_id == order_id
        ).order_by(OrderAudit.created_at.asc()).all()

        return [
            {
                "event_type": audit.event_type,
                "user_id": audit.user_id,
                "metadata": audit.metadata,
                "created_at": audit.created_at,
            }
            for audit in audits
        ]
