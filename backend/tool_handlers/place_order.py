"""
Place order tool handler.

Security:
- Authentication REQUIRED
- User MUST have explicitly approved
- AI assistants CANNOT manufacture approval
- All validations re-run server-side
- Idempotency protection via keys
- Policy Kernel enforces all rules
"""
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session

from ..database.models import open_app_session, clear_rls_user
from ..services.commerce_service import OrderService


async def handle(arguments: Dict[str, Any], user_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Place order from preview.

    CRITICAL SECURITY:
    - User MUST have explicitly approved the order
    - AI assistants CANNOT decide to approve
    - All validations are re-run server-side
    - Preview expiry is checked
    - Idempotency key prevents duplicates

    Args:
        arguments: {
            "preview_id": str,
            "idempotency_key": str (optional)
        }
        user_id: Authenticated user ID (REQUIRED)

    Returns:
        {
            "order_id": str,
            "status": str,  # PENDING, CONFIRMED, PLACED
            "total_paise": int,
            "created_at": str,
            "requires_approval": bool,
            "message": str
        }
    """
    # Authentication required
    if not user_id:
        raise ValueError("Authentication required")

    # Validate arguments
    preview_id = arguments.get("preview_id")
    if not preview_id:
        raise ValueError("preview_id is required")

    idempotency_key = arguments.get("idempotency_key")

    db: Session = open_app_session(user_id)
    try:
        # Place order (using existing service and Policy Kernel)
        # This will:
        # 1. Validate preview exists and not expired
        # 2. Re-run all validations
        # 3. Check idempotency
        # 4. Create order in PENDING state
        # 5. Record audit trail
        order = OrderService.place_order(db, preview_id, user_id, idempotency_key)

        # Determine message based on order state
        message = "Order created successfully."
        if order.total_paise > 200000:  # ₹2000 in paise
            message += " Order exceeds ₹2000 and requires explicit approval before placement."

        return {
            "order_id": order.id,
            "status": order.status,
            "total_paise": order.total_paise,
            "created_at": order.created_at.isoformat(),
            "requires_approval": order.total_paise > 200000,
            "message": message,
        }
    finally:
        try:
            clear_rls_user(db)
        finally:
            db.close()
