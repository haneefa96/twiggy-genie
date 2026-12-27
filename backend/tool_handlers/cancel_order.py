"""
Cancel order tool handler.

Security:
- Authentication REQUIRED
- User can only cancel their own orders
- Cannot cancel after placement
- Calls existing OrderService (no business logic duplication)
"""
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session

from ..database.models import open_app_session, clear_rls_user
from ..services.commerce_service import OrderService


async def handle(arguments: Dict[str, Any], user_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Cancel order.

    Args:
        arguments: {"order_id": str}
        user_id: Authenticated user ID (REQUIRED)

    Returns:
        {
            "order_id": str,
            "status": str,  # CANCELLED
            "cancelled_at": str,
            "message": str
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
        # Cancel order (using existing service)
        # This enforces:
        # - Order exists and belongs to user
        # - Order not already cancelled
        # - Order not yet placed
        order = OrderService.cancel_order(db, order_id, user_id)

        return {
            "order_id": order.id,
            "status": order.status,
            "cancelled_at": order.cancelled_at.isoformat(),
            "message": "Order cancelled successfully",
        }
    finally:
        try:
            clear_rls_user(db)
        finally:
            db.close()
