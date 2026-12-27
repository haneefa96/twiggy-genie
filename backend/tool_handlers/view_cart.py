"""
View cart tool handler.

Security:
- Authentication REQUIRED
- User can only view their own cart
- Calls existing CartService (no business logic duplication)
"""
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session

from ..database.models import Cart, open_app_session, clear_rls_user
from ..services.commerce_service import CartService


async def handle(arguments: Dict[str, Any], user_id: Optional[str] = None) -> Dict[str, Any]:
    """
    View cart contents.

    Args:
        arguments: {} (no arguments)
        user_id: Authenticated user ID (REQUIRED)

    Returns:
        {
            "cart_id": str|null,
            "restaurant_id": str|null,
            "items": [
                {
                    "item_id": str,
                    "dish_id": str,
                    "dish_name": str,
                    "quantity": int,
                    "unit_price_paise": int,
                    "total_paise": int
                }
            ],
            "subtotal_paise": int,
            "estimated_tax_paise": int,
            "total_paise": int,
            "version": int
        }
    """
    # Authentication required
    if not user_id:
        raise ValueError("Authentication required")

    db: Session = open_app_session(user_id)
    try:
        # Get user's cart
        cart = db.query(Cart).filter(Cart.user_id == user_id).first()

        if not cart:
            # Return empty cart
            return {
                "cart_id": None,
                "restaurant_id": None,
                "items": [],
                "subtotal_paise": 0,
                "estimated_tax_paise": 0,
                "total_paise": 0,
                "version": 0,
            }

        # Get cart with items (using existing service)
        cart_data = CartService.get_cart_with_items(db, cart.id)
        return cart_data

    finally:
        try:
            clear_rls_user(db)
        finally:
            db.close()
