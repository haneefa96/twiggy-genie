"""
Track order tool handler.

Security:
- Authentication REQUIRED
- User can only track their own orders
- Calls existing OrderService (no business logic duplication)
"""
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session

from ..database.models import open_app_session, clear_rls_user
from ..services.commerce_service import OrderService


async def handle(arguments: Dict[str, Any], user_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Track order status.

    Args:
        arguments: {"order_id": str}
        user_id: Authenticated user ID (REQUIRED)

    Returns:
        {
            "order_id": str,
            "status": str,  # PENDING, CONFIRMED, PLACED, CANCELLED
            "total_paise": int,
            "budget_ok": bool,
            "diet_ok": bool,
            "allergen_status": str,
            "created_at": str,
            "confirmed_at": str|null,
            "placed_at": str|null,
            "cancelled_at": str|null
        }
    """
    # Authentication required
    if not user_id:
        raise ValueError("Authentication required")

    # Validate arguments
    order_id = arguments.get("order_id")
    if not order_id:
        raise ValueError("order_id is required")

    db: Session = open_app_session(user_id)
    try:
        # Get order (enforces ownership via user_id filter)
        order = OrderService.get_order(db, order_id, user_id)

        if not order:
            raise ValueError(f"Order {order_id} not found")

        return {
            "order_id": order.id,
            "status": order.status,
            "total_paise": order.total_paise,
            "budget_ok": order.budget_ok,
            "diet_ok": order.diet_ok,
            "allergen_status": order.allergen_status,
            "created_at": order.created_at.isoformat(),
            "confirmed_at": order.approved_at.isoformat() if order.approved_at else None,
            "placed_at": order.placed_at.isoformat() if order.placed_at else None,
            "cancelled_at": order.cancelled_at.isoformat() if order.cancelled_at else None,
        }
    finally:
        try:
            clear_rls_user(db)
        finally:
            db.close()
