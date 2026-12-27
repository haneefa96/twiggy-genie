"""
Policy Kernel - Deterministic business logic enforcement.
No LLM or AI decision making here - all policy decisions are made programmatically.

Policy States for Allergen Safety:
- PRESENT: Allergen is in dish and user is allergic
- NOT_DECLARED: Allergen not in dish, user not allergic
- UNKNOWN: Allergen not declared in dish, user allergic
- CONFLICT: Allergen in dish and user allergic (UNSAFE)
"""
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Tuple, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from ..database.models import (
    Cart, CartItem, OrderPreview, Order, CartSnapshot, OrderAudit,
    User, UserProfile, Restaurant, Dish, APIToken
)
from ..config import ORDER_CONFIRMATION_EXPIRE_MINUTES, BUDGET_OVER_REQUIRES_APPROVAL
from ..security import hash_token, generate_token


# Allergen safety states
ALLERGEN_PRESENT = "PRESENT"
ALLERGEN_NOT_DECLARED = "NOT_DECLARED"
ALLERGEN_UNKNOWN = "UNKNOWN"
ALLERGEN_CONFLICT = "CONFLICT"

# Order status values
ORDER_PENDING = "PENDING"
ORDER_CONFIRMED = "CONFIRMED"
ORDER_PLACED = "PLACED"
ORDER_CANCELLED = "CANCELLED"


def get_allergen_safety_status(user_allergens: List[str], dish_allergens: List[str]) -> str:
    """
    Determine allergen safety status.

    Args:
        user_allergens: List of allergens user is allergic to
        dish_allergens: List of allergens in the dish

    Returns:
        Status string: PRESENT, NOT_DECLARED, UNKNOWN, or CONFLICT
    """
    user_allergens_set = set(user_allergens)
    dish_allergens_set = set(dish_allergens)

    # If user has no allergens, they can't have a conflict
    if not user_allergens_set:
        return ALLERGEN_NOT_DECLARED

    # Empty declarations mean unknown allergen content, never allergen-free.
    if not dish_allergens_set:
        return ALLERGEN_UNKNOWN

    # Check for conflicts
    conflicts = user_allergens_set.intersection(dish_allergens_set)

    if conflicts:
        return ALLERGEN_CONFLICT

    # Known declarations do not conflict, but absence of the user's allergen
    # is not represented as proof that the dish is allergen-free.
    if dish_allergens_set:
        # Check if any allergen in dish was unknown (not declared but potentially present)
        # For now, we treat undeclared as NOT_DECLARED
        return ALLERGEN_NOT_DECLARED

    return ALLERGEN_NOT_DECLARED


def check_diet_compatibility(user_diet: str, dish_veg_type: str) -> bool:
    """
    Check if dish is compatible with user's diet.

    Args:
        user_diet: User's diet preference
        dish_veg_type: Dish's veg type

    Returns:
        True if compatible, False otherwise
    """
    diet_compatibility = {
        "veg": ["veg"],
        "jain": ["veg", "jain"],  # Jain food is always vegetarian
        "eggetarian": ["veg", "egg"],
        "nonveg": ["veg", "egg", "nonveg"],
    }

    allowed = diet_compatibility.get(user_diet, [])
    return dish_veg_type in allowed


def check_jain_compatibility(jain_friendly: Optional[bool], dish_veg_type: str) -> bool:
    """
    Check if dish is Jain-friendly.

    Args:
        jain_friendly: Whether dish is marked as Jain-friendly
        dish_veg_type: Dish's veg type

    Returns:
        True if Jain-friendly
    """
    return jain_friendly is True and dish_veg_type == "veg"


def validate_cart_for_order(
    db: Session,
    cart: Cart,
    user_profile: UserProfile
) -> Tuple[bool, Dict[str, Any], str]:
    """
    Validate cart contents for order creation.

    Args:
        db: Database session
        cart: Cart to validate
        user_profile: User's profile

    Returns:
        Tuple of (is_valid, validation_result, allergen_status)
    """
    validation_result = {
        "total_paise": 0,
        "budget_ok": True,
        "diet_ok": True,
        "allergen_status": ALLERGEN_NOT_DECLARED,
        "jain_safe": True,
        "restaurant_open": True,
        "dishes_available": True,
        "requires_approval": False,
        "items": [],
        "errors": [],
    }

    # Check restaurant availability
    if cart.restaurant_id:
        restaurant = db.query(Restaurant).filter(Restaurant.id == cart.restaurant_id).first()
        if not restaurant or not restaurant.is_open:
            validation_result["restaurant_open"] = False
            validation_result["errors"].append("Restaurant is not open")
    else:
        validation_result["errors"].append("Cart has no restaurant")
        return False, validation_result, ALLERGEN_NOT_DECLARED

    # Check cart items
    for item in cart.items:
        dish = db.query(Dish).filter(Dish.id == item.dish_id).first()

        if not dish:
            validation_result["dishes_available"] = False
            validation_result["errors"].append(f"Dish {item.dish_id} not found")
            continue

        if dish.restaurant_id != cart.restaurant_id:
            validation_result["errors"].append(f"Dish {item.dish_id} belongs to different restaurant")

        # Calculate price
        item_total = item.quantity * dish.price * 100  # Price is in rupees, convert to paise
        validation_result["total_paise"] += item_total
        validation_result["items"].append({
            "dish_id": item.dish_id,
            "dish_name": dish.name,
            "quantity": item.quantity,
            "unit_price_paise": dish.price * 100,
            "total_paise": item_total,
        })

        # Check diet compatibility
        if not check_diet_compatibility(user_profile.diet, dish.veg_type):
            validation_result["diet_ok"] = False
            validation_result["errors"].append(f"Dish {dish.name} not compatible with {user_profile.diet} diet")

        # Check allergen safety
        allergen_status = get_allergen_safety_status(user_profile.allergens, dish.allergens)
        if allergen_status == ALLERGEN_CONFLICT:
            validation_result["allergen_status"] = ALLERGEN_CONFLICT
            validation_result["errors"].append(f"Dish {dish.name} contains allergen(s) user is allergic to")
        elif allergen_status == ALLERGEN_UNKNOWN:
            if validation_result["allergen_status"] != ALLERGEN_CONFLICT:
                validation_result["allergen_status"] = ALLERGEN_UNKNOWN
            validation_result["errors"].append(
                f"Dish {dish.name} has undeclared allergen data; allergen safety is unknown"
            )

        # Check Jain compatibility
        if not check_jain_compatibility(dish.jain_friendly, dish.veg_type):
            validation_result["jain_safe"] = False
            if user_profile.diet == "jain":
                validation_result["diet_ok"] = False
                validation_result["errors"].append(f"Dish {dish.name} is not confirmed Jain-friendly")

        # Check dish availability
        if not dish.rating:  # Simplified: rating of 0 means unavailable
            validation_result["dishes_available"] = False
            validation_result["errors"].append(f"Dish {dish.name} is not available")

    # Check budget
    validation_result["budget_ok"] = validation_result["total_paise"] <= user_profile.budget_paise
    if not validation_result["budget_ok"]:
        validation_result["errors"].append(f"Order total exceeds budget")

    # Check if approval required
    validation_result["requires_approval"] = validation_result["total_paise"] > (BUDGET_OVER_REQUIRES_APPROVAL * 100)  # Convert rupees to paise

    is_valid = (
        validation_result["budget_ok"] and
        validation_result["diet_ok"] and
        (user_profile.diet != "jain" or validation_result["jain_safe"]) and
        validation_result["allergen_status"] != ALLERGEN_CONFLICT and
        validation_result["allergen_status"] != ALLERGEN_UNKNOWN and
        validation_result["restaurant_open"] and
        validation_result["dishes_available"]
    )

    return is_valid, validation_result, validation_result["allergen_status"]


def create_order_preview(
    db: Session,
    cart: Cart,
    user_profile: UserProfile
) -> OrderPreview:
    """
    Create an order preview.

    Args:
        db: Database session
        cart: Cart to preview
        user_profile: User's profile

    Returns:
        OrderPreview object
    """
    is_valid, validation_result, allergen_status = validate_cart_for_order(db, cart, user_profile)

    confirmation_expires_at = datetime.now(timezone.utc) + timedelta(minutes=ORDER_CONFIRMATION_EXPIRE_MINUTES)
    preview_created_at = datetime.utcnow()

    previous_preview = db.query(OrderPreview).filter(OrderPreview.cart_id == cart.id).first()
    if previous_preview:
        db.delete(previous_preview)
        db.flush()

    preview = OrderPreview(
        id=str(uuid.uuid4()),
        cart_id=cart.id,
        restaurant_id=cart.restaurant_id,
        total_paise=validation_result["total_paise"],
        budget_paise=user_profile.budget_paise,
        budget_ok=validation_result["budget_ok"],
        diet_ok=validation_result["diet_ok"],
        allergen_status=allergen_status,
        jain_safe=validation_result["jain_safe"],
        restaurant_open=validation_result["restaurant_open"],
        dishes_available=validation_result["dishes_available"],
        requires_approval=validation_result["requires_approval"],
        confirmation_expires_at=confirmation_expires_at,
        created_at=preview_created_at,
    )
    db.add(preview)
    db.commit()
    db.refresh(preview)

    return preview


def place_order(
    db: Session,
    preview_id: str,
    user_id: str,
    idempotency_key: Optional[str] = None
) -> Order:
    """
    Place an order from a preview.

    Args:
        db: Database session
        preview_id: ID of the order preview
        user_id: User placing the order
        idempotency_key: Optional idempotency key

    Returns:
        Order object

    Raises:
        ValueError: If preview doesn't exist, is expired, or validation fails
    """
    preview = db.query(OrderPreview).filter(OrderPreview.id == preview_id).with_for_update().first()

    if not preview:
        raise ValueError("Order preview not found")

    # Check expiry
    now = get_utc_now()
    expiry = preview.confirmation_expires_at

    # Handle both naive and aware datetimes
    if expiry.tzinfo is None:
        # Preview has naive datetime, compare with naive now
        now = datetime.now(timezone.utc).replace(tzinfo=None)

    if now > expiry:
        raise ValueError("Order preview has expired")

    # Revalidate
    cart = db.query(Cart).filter(Cart.id == preview.cart_id).first()
    if not cart or cart.user_id != user_id:
        raise ValueError("Cart not found or doesn't belong to user")

    if cart.updated_at and preview.created_at:
        cart_updated_at = cart.updated_at
        preview_created_at = preview.created_at
        if cart_updated_at.tzinfo is None:
            cart_updated_at = cart_updated_at.replace(tzinfo=timezone.utc)
        if preview_created_at.tzinfo is None:
            preview_created_at = preview_created_at.replace(tzinfo=timezone.utc)
        if cart_updated_at > preview_created_at:
            raise ValueError("Cart changed after preview. Please create a new preview.")

    user_profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    if not user_profile:
        raise ValueError("User profile not found")
    is_valid, validation_result, allergen_status = validate_cart_for_order(db, cart, user_profile)

    if not is_valid:
        db.rollback()
        raise ValueError(f"Order validation failed: {', '.join(validation_result['errors'])}")

    preview_values = (
        preview.total_paise,
        preview.budget_paise,
        preview.budget_ok,
        preview.diet_ok,
        preview.allergen_status,
        preview.jain_safe,
        preview.restaurant_open,
        preview.dishes_available,
    )
    current_values = (
        validation_result["total_paise"],
        user_profile.budget_paise,
        validation_result["budget_ok"],
        validation_result["diet_ok"],
        allergen_status,
        validation_result["jain_safe"],
        validation_result["restaurant_open"],
        validation_result["dishes_available"],
    )
    if preview_values != current_values:
        raise ValueError("Order preview is stale. Please create a new preview.")

    # Check if order already exists with this idempotency key
    if idempotency_key:
        existing_order = db.query(Order).filter(
            Order.user_id == user_id,
            Order.idempotency_key == idempotency_key,
            Order.status != ORDER_CANCELLED
        ).first()

        if existing_order:
            db.delete(preview)
            db.commit()
            return existing_order

    # Create cart snapshot
    cart_items_by_dish = {item.dish_id: item for item in cart.items}
    snapshot_items = [
        {
            "item_id": cart_items_by_dish[item["dish_id"]].id,
            "dish_id": item["dish_id"],
            "dish_name": item["dish_name"],
            "quantity": item["quantity"],
            "unit_price_paise": item["unit_price_paise"],
            "total_paise": item["total_paise"],
        }
        for item in validation_result["items"]
    ]
    cart_data = {
        "cart_id": cart.id,
        "restaurant_id": cart.restaurant_id,
        "items": snapshot_items,
        "total_paise": validation_result["total_paise"],
        "version": cart.version,
        "profile_version": user_profile.version,
        "confirmation_expires_at": preview.confirmation_expires_at.isoformat(),
    }
    from ..services.delivery_estimation import estimate_delivery_eta_minutes

    cart_data["eta_minutes"] = estimate_delivery_eta_minutes(
        db,
        cart.restaurant_id,
        [item["dish_id"] for item in snapshot_items],
        user_profile.delivery_lat,
        user_profile.delivery_lng,
    )
    cart_data["eta_is_estimate"] = cart_data["eta_minutes"] is not None

    cart_snapshot = CartSnapshot(
        id=str(uuid.uuid4()),
        cart_id=cart.id,
        cart_data=cart_data,
    )
    db.add(cart_snapshot)
    db.flush()

    # Create order
    order = Order(
        id=str(uuid.uuid4()),
        user_id=user_id,
        cart_snapshot_id=cart_snapshot.id,
        restaurant_id=preview.restaurant_id,
        total_paise=validation_result["total_paise"],
        budget_paise=preview.budget_paise,
        budget_ok=preview.budget_ok,
        diet_ok=preview.diet_ok,
        allergen_status=preview.allergen_status,
        jain_safe=preview.jain_safe,
        approved_by_user=False,  # User must approve before placement
        approved_at=None,
        placed_at=None,
        cancelled_at=None,
        status=ORDER_PENDING,
        idempotency_key=idempotency_key,
    )

    db.add(order)
    # Confirmation IDs are single-use; a later preview gets a new ID.
    db.delete(preview)
    try:
        db.commit()
        db.refresh(order)
    except IntegrityError:
        db.rollback()
        existing_order = db.query(Order).filter(
            Order.user_id == user_id,
            Order.idempotency_key == idempotency_key,
            Order.status != ORDER_CANCELLED,
        ).first()
        if existing_order:
            return existing_order
        raise

    # Record audit event
    audit = OrderAudit(
        id=str(uuid.uuid4()),
        order_id=order.id,
        event_type="CREATED",
        user_id=user_id,
        details={"cart_snapshot_id": cart_snapshot.id},
    )
    db.add(audit)
    db.commit()

    return order


def approve_order(db: Session, order_id: str, user_id: str) -> Order:
    """
    Approve an order (explicit user consent).

    Args:
        db: Database session
        order_id: Order to approve
        user_id: User approving

    Returns:
        Approved Order object

    Raises:
        ValueError: If order doesn't exist, doesn't belong to user, or already approved
    """
    order = db.query(Order).filter(Order.id == order_id).first()

    if not order:
        raise ValueError("Order not found")

    if order.user_id != user_id:
        raise ValueError("Order does not belong to user")

    if order.cancelled_at or order.placed_at:
        raise ValueError("Only unplaced orders can be approved")

    if order.approved_by_user:
        raise ValueError("Order is already approved")

    _validate_order_before_approval_or_placement(db, order)

    order.approved_by_user = True
    order.approved_at = datetime.now(timezone.utc)
    order.status = ORDER_CONFIRMED

    db.commit()
    db.refresh(order)

    # Record audit event
    audit = OrderAudit(
        id=str(uuid.uuid4()),
        order_id=order.id,
        event_type="APPROVED",
        user_id=user_id,
        details={},
    )
    db.add(audit)
    db.commit()

    return order


def place_confirmed_order(db: Session, order_id: str, user_id: str) -> Order:
    """Place an order only after explicit user approval."""
    order = db.query(Order).filter(Order.id == order_id).first()

    if not order:
        raise ValueError("Order not found")
    if order.user_id != user_id:
        raise ValueError("Order does not belong to user")
    if not order.approved_by_user:
        raise ValueError("Order has not been explicitly approved")
    if order.cancelled_at:
        raise ValueError("Cancelled orders cannot be placed")
    if order.placed_at:
        return order

    _validate_order_before_approval_or_placement(db, order)

    order.placed_at = datetime.now(timezone.utc)
    order.status = ORDER_PLACED
    db.commit()
    db.refresh(order)

    audit = OrderAudit(
        id=str(uuid.uuid4()),
        order_id=order.id,
        event_type="PLACED",
        user_id=user_id,
        details={},
    )
    db.add(audit)
    db.commit()
    db.refresh(order)
    return order


def _validate_order_before_approval_or_placement(db: Session, order: Order) -> None:
    snapshot = order.cart_snapshot
    cart_data = snapshot.cart_data if snapshot else None
    if not cart_data or not cart_data.get("confirmation_expires_at"):
        raise ValueError("Order confirmation is missing. Create a new preview.")

    try:
        expires_at = datetime.fromisoformat(cart_data["confirmation_expires_at"])
    except (TypeError, ValueError):
        raise ValueError("Order confirmation is invalid. Create a new preview.")
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if get_utc_now() > expires_at:
        raise ValueError("Order preview has expired. Create a new preview.")

    cart = db.query(Cart).filter(
        Cart.id == cart_data.get("cart_id"),
        Cart.user_id == order.user_id,
    ).first()
    if not cart or cart.id != snapshot.cart_id or cart.restaurant_id != order.restaurant_id:
        raise ValueError("Order cart is no longer available. Create a new preview.")
    if cart.version != cart_data.get("version"):
        raise ValueError("Cart changed after order creation. Create a new preview.")

    profile = db.query(UserProfile).filter(UserProfile.user_id == order.user_id).first()
    if not profile:
        raise ValueError("User profile is no longer available. Create a new preview.")
    if profile.version != cart_data.get("profile_version"):
        raise ValueError("Profile changed after order creation. Create a new preview.")

    is_valid, validation_result, allergen_status = validate_cart_for_order(db, cart, profile)
    if not is_valid:
        raise ValueError(
            f"Order policy validation failed: {', '.join(validation_result['errors'])}"
        )

    current_items_by_dish = {item.dish_id: item for item in cart.items}
    current_items = [
        {
            "item_id": current_items_by_dish[item["dish_id"]].id,
            "dish_id": item["dish_id"],
            "dish_name": item["dish_name"],
            "quantity": item["quantity"],
            "unit_price_paise": item["unit_price_paise"],
            "total_paise": item["total_paise"],
        }
        for item in validation_result["items"]
    ]
    if current_items != cart_data.get("items"):
        raise ValueError("Order items changed after order creation. Create a new preview.")

    if (
        validation_result["total_paise"] != order.total_paise
        or cart_data.get("total_paise") != order.total_paise
        or profile.budget_paise != order.budget_paise
        or validation_result["budget_ok"] != order.budget_ok
        or validation_result["diet_ok"] != order.diet_ok
        or allergen_status != order.allergen_status
        or validation_result["jain_safe"] != order.jain_safe
    ):
        raise ValueError("Order policy changed after order creation. Create a new preview.")


def cancel_order(db: Session, order_id: str, user_id: str) -> Order:
    """
    Cancel an order.

    Args:
        db: Database session
        order_id: Order to cancel
        user_id: User cancelling

    Returns:
        Cancelled Order object

    Raises:
        ValueError: If order doesn't exist, doesn't belong to user, or already cancelled
    """
    order = db.query(Order).filter(Order.id == order_id).first()

    if not order:
        raise ValueError("Order not found")

    if order.user_id != user_id:
        raise ValueError("Order does not belong to user")

    if order.cancelled_at:
        raise ValueError("Order is already cancelled")

    if order.placed_at:
        raise ValueError("Cannot cancel order that has been placed")

    order.cancelled_at = datetime.now(timezone.utc)
    order.status = ORDER_CANCELLED

    db.commit()
    db.refresh(order)

    # Record audit event
    audit = OrderAudit(
        id=str(uuid.uuid4()),
        order_id=order.id,
        event_type="CANCELLED",
        user_id=user_id,
        details={},
    )
    db.add(audit)
    db.commit()

    return order


def get_utc_now() -> datetime:
    """Get current UTC time."""
    return datetime.now(timezone.utc)


def calculate_total_price(items: List[Dict[str, Any]]) -> int:
    """
    Calculate total price for cart items.

    Args:
        items: List of cart items with quantity and unit_price_paise

    Returns:
        Total price in paise
    """
    total = 0
    for item in items:
        total += item.get("quantity", 1) * item.get("unit_price_paise", 0)
    return total
