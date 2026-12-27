"""
Preview order tool handler.

Security:
- Authentication REQUIRED
- Calls Policy Kernel for all validations
- Preview does NOT count as approval
- All business rules enforced server-side
"""
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session

from ..database.models import Cart, open_app_session, clear_rls_user, UserProfile
from ..services.delivery_estimation import estimate_delivery_eta_minutes
from ..services.commerce_service import CartService, OrderService


async def handle(arguments: Dict[str, Any], user_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Preview order with validations.

    This creates an order preview with comprehensive validation:
    - Budget check
    - Diet compatibility
    - Allergen safety
    - Jain-friendly check
    - Restaurant availability
    - Item availability

    IMPORTANT: Preview does NOT count as user approval!

    Args:
        arguments: {} (no arguments)
        user_id: Authenticated user ID (REQUIRED)

    Returns:
        {
            "preview_id": str,
            "restaurant_id": str,
            "restaurant_name": str,
            "total_paise": int,
            "budget_paise": int,
            "budget_ok": bool,
            "diet_ok": bool,
            "allergen_status": str,  # PRESENT|NOT_DECLARED|UNKNOWN|CONFLICT
            "jain_safe": bool,
            "restaurant_open": bool,
            "items_available": bool,
            "requires_approval": bool,  # True if total > ₹2000
            "can_proceed": bool,  # True if all checks pass
            "confirmation_expires_at": str,  # ISO datetime
            "issues": list[str]  # List of validation issues
        }
    """
    # Authentication required
    if not user_id:
        raise ValueError("Authentication required")

    db: Session = open_app_session(user_id)
    try:
        # Get user's cart
        cart = db.query(Cart).filter(Cart.user_id == user_id).first()
        if not cart or not cart.items:
            raise ValueError("Cart is empty. Add items to cart first.")

        # Create preview (using existing service and Policy Kernel)
        preview = OrderService.preview_order(db, cart.id, user_id)
        profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()

        # Get restaurant name
        from ..database.models import Restaurant
        restaurant = db.query(Restaurant).filter(Restaurant.id == preview.restaurant_id).first()

        # Determine if order can proceed
        can_proceed = (
            preview.budget_ok and
            preview.diet_ok and
            (profile.diet != "jain" or preview.jain_safe) and
            preview.allergen_status != "CONFLICT" and
            preview.restaurant_open and
            preview.dishes_available
        )

        # Collect issues
        issues = []
        if not preview.budget_ok:
            issues.append(f"Order total (₹{preview.total_paise//100}) exceeds budget (₹{preview.budget_paise//100})")
        if not preview.diet_ok:
            issues.append("Some items not compatible with dietary restrictions")
        if profile.diet == "jain" and not preview.jain_safe:
            issues.append("Some items are not confirmed Jain-friendly")
        if preview.allergen_status == "CONFLICT":
            issues.append("Items contain allergens user is allergic to")
        if not preview.restaurant_open:
            issues.append("Restaurant is currently closed")
        if not preview.dishes_available:
            issues.append("Some items are not available")

        cart_details = CartService.get_cart_with_items(db, cart.id)
        eta_minutes = estimate_delivery_eta_minutes(
            db,
            cart.restaurant_id,
            [item.dish_id for item in cart.items],
            profile.delivery_lat,
            profile.delivery_lng,
        )
        return {
            "preview_id": preview.id,
            "restaurant_id": preview.restaurant_id,
            "restaurant_name": restaurant.name if restaurant else "Unknown",
            "total_paise": preview.total_paise,
            "budget_paise": preview.budget_paise,
            "budget_ok": preview.budget_ok,
            "diet_ok": preview.diet_ok,
            "allergen_status": preview.allergen_status,
            "jain_safe": preview.jain_safe,
            "restaurant_open": preview.restaurant_open,
            "items_available": preview.dishes_available,
            "requires_approval": preview.requires_approval,
            "can_proceed": can_proceed,
            "confirmation_expires_at": preview.confirmation_expires_at.isoformat(),
            "issues": issues,
            "items": cart_details["items"],
            "subtotal_paise": cart_details["subtotal_paise"],
            "eta_minutes": eta_minutes,
            "eta_is_estimate": eta_minutes is not None,
        }
    finally:
        try:
            clear_rls_user(db)
        finally:
            db.close()
