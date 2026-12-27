"""
Add to cart tool handler.

Security:
- Authentication REQUIRED
- User identity from verified token (not from arguments)
- Cart ownership enforced by database queries
- Calls existing CartService (no business logic duplication)
"""
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session

from ..database.models import Cart, Dish, open_app_session, clear_rls_user
from ..services.commerce_service import CartService


async def handle(arguments: Dict[str, Any], user_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Add item to cart.

    Args:
        arguments: {
            "dish_id": str,
            "quantity": int (default 1)
        }
        user_id: Authenticated user ID (REQUIRED)

    Returns:
        {
            "cart_id": str,
            "cart_item_id": str,
            "dish_id": str,
            "dish_name": str,
            "quantity": int,
            "unit_price_paise": int,
            "total_paise": int,
            "restaurant_id": str
        }
    """
    # Authentication required
    if not user_id:
        raise ValueError("Authentication required")

    # Validate arguments
    dish_id = arguments.get("dish_id")
    if not dish_id:
        raise ValueError("dish_id is required")

    quantity = arguments.get("quantity", 1)
    if not isinstance(quantity, int) or quantity < 1 or quantity > 100:
        raise ValueError("quantity must be integer between 1 and 100")

    db: Session = open_app_session(user_id)
    try:
        # Get or create cart for user
        # Note: User can only have one active cart
        cart = db.query(Cart).filter(Cart.user_id == user_id).first()
        if not cart:
            cart = CartService.create_cart(db, user_id)

        # Get dish to validate it exists
        dish = db.query(Dish).filter(Dish.id == dish_id).first()
        if not dish:
            raise ValueError(f"Dish {dish_id} not found")

        # Check if adding from different restaurant
        if cart.restaurant_id and cart.restaurant_id != dish.restaurant_id:
            raise ValueError(
                f"Cart already contains items from restaurant {cart.restaurant_id}. "
                f"Cannot add items from {dish.restaurant_id}. "
                f"Clear cart first to order from a different restaurant."
            )

        # Add item to cart (using existing service)
        item = CartService.add_item(db, cart.id, dish_id, quantity)

        return {
            "cart_id": cart.id,
            "cart_item_id": item.id,
            "dish_id": item.dish_id,
            "dish_name": dish.name,
            "quantity": item.quantity,
            "unit_price_paise": item.unit_price_paise,
            "total_paise": item.quantity * item.unit_price_paise,
            "restaurant_id": cart.restaurant_id,
        }
    finally:
        try:
            clear_rls_user(db)
        finally:
            db.close()
