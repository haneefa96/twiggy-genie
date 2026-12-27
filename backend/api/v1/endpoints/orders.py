"""
Order endpoints.
"""
import asyncio
import json
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from backend.schemas import (
    OrderApprovalRequest,
    OrderPreviewResponse,
    OrderResponse,
    OrderPlaceRequest,
    OrderItemResponse,
)
from backend.services.commerce_service import CartService, OrderService
from backend.services.delivery_estimation import estimate_delivery_eta_minutes
from backend.config import APP_ENV
from backend.dependencies import (
    get_db,
    get_current_auth_from_header,
    get_current_user_from_header,
)
from backend.database.models import (
    Dish,
    Order,
    open_app_session,
    clear_rls_user,
)

router = APIRouter(prefix="/api", tags=["orders"])


def _order_response(db: Session, order: Order) -> OrderResponse:
    """Build an order response from persisted order and immutable cart snapshot."""
    snapshot = order.cart_snapshot.cart_data if order.cart_snapshot else None
    snapshot_items = snapshot.get("items", []) if snapshot else []
    dish_ids = [item["dish_id"] for item in snapshot_items if item.get("dish_id")]
    dish_names = {
        dish.id: dish.name
        for dish in db.query(Dish).filter(Dish.id.in_(dish_ids)).all()
    } if dish_ids else {}

    items = [
        OrderItemResponse(
            dish_id=item["dish_id"],
            dish_name=item.get("dish_name") or dish_names.get(item["dish_id"]),
            quantity=item["quantity"],
            unit_price_paise=item["unit_price_paise"],
            total_paise=item["quantity"] * item["unit_price_paise"],
        )
        for item in snapshot_items
    ]
    subtotal = sum(item.total_paise for item in items) if snapshot is not None else None
    return OrderResponse.model_validate(order).model_copy(update={
        "restaurant_name": order.restaurant.name if order.restaurant else None,
        "items": items,
        "subtotal_paise": subtotal,
        "tax_paise": 0 if snapshot is not None else None,
        "delivery_charge_paise": None,
        "eta_minutes": snapshot.get("eta_minutes") if snapshot else None,
        "eta_is_estimate": bool(snapshot and snapshot.get("eta_is_estimate")),
    })


@router.post("/carts/{cart_id}/preview", response_model=OrderPreviewResponse)
def preview_order(
    cart_id: str,
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db)
):
    """Create order preview with all validations."""
    cart = CartService.get_cart(db, cart_id)
    if not cart:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cart not found")

    if cart.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cart does not belong to user")

    try:
        preview = OrderService.preview_order(db, cart_id, current_user.id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    profile = current_user.profile
    cart_details = CartService.get_cart_with_items(db, cart_id)
    eta_minutes = estimate_delivery_eta_minutes(
        db,
        cart.restaurant_id,
        [item.dish_id for item in cart.items],
        profile.delivery_lat,
        profile.delivery_lng,
    )

    return OrderPreviewResponse(
        id=preview.id,
        cart_id=preview.cart_id,
        restaurant_id=preview.restaurant_id,
        total_paise=preview.total_paise,
        budget_paise=preview.budget_paise,
        budget_ok=preview.budget_ok,
        diet_ok=preview.diet_ok,
        allergen_status=preview.allergen_status,
        jain_safe=preview.jain_safe,
        restaurant_open=preview.restaurant_open,
        dishes_available=preview.dishes_available,
        requires_approval=preview.requires_approval,
        confirmation_expires_at=preview.confirmation_expires_at,
        created_at=preview.created_at,
        can_proceed=(
            preview.budget_ok
            and preview.diet_ok
            and (profile.diet != "jain" or preview.jain_safe)
            and preview.allergen_status != "CONFLICT"
            and preview.restaurant_open
            and preview.dishes_available
        ),
        issues=[
            issue
            for issue in [
                None if preview.budget_ok else "Order total exceeds budget",
                None if preview.diet_ok else "Some items are incompatible with the dietary restriction",
                None if preview.allergen_status != "CONFLICT" else "Items contain allergens from the user's profile",
                None if preview.restaurant_open else "Restaurant is currently closed",
                None if preview.dishes_available else "Some dishes are unavailable",
            ]
            if issue
        ],
        eta_minutes=eta_minutes,
        eta_is_estimate=eta_minutes is not None,
        items=cart_details["items"],
        subtotal_paise=cart_details["subtotal_paise"],
    )


@router.post("/previews/{preview_id}/place", response_model=OrderResponse)
def place_order(
    preview_id: str,
    request: OrderPlaceRequest,
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db)
):
    """Place order from preview."""
    try:
        order = OrderService.place_order(
            db,
            preview_id,
            current_user.id,
            idempotency_key=request.idempotency_key
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    return _order_response(db, order)


@router.post("/orders/{order_id}/approve", response_model=OrderResponse)
def approve_order(
    order_id: str,
    request: OrderApprovalRequest | None = None,
    authenticated=Depends(get_current_auth_from_header),
    db: Session = Depends(get_db)
):
    """Approve order (explicit user consent required before placement)."""
    if authenticated.api_token.requires_approval:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This token cannot approve orders. Use a user session for explicit approval.",
        )
    try:
        order = OrderService.approve_order(
            db,
            order_id,
            authenticated.user.id,
            acknowledged_total_paise=request.acknowledged_total_paise if request else None,
        )
    except ValueError as e:
        code = status.HTTP_404_NOT_FOUND if str(e) == "Order not found" else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=str(e))

    return _order_response(db, order)


@router.post("/orders/{order_id}/simulate/advance", response_model=OrderResponse)
def advance_simulated_order(
    order_id: str,
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db),
):
    """Advance the local order simulator by one lifecycle state."""
    if APP_ENV == "production":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    try:
        order = OrderService.advance_simulated_lifecycle(db, order_id, current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return _order_response(db, order)


@router.post("/orders/{order_id}/place", response_model=OrderResponse)
def place_confirmed_order(
    order_id: str,
    authenticated=Depends(get_current_auth_from_header),
    db: Session = Depends(get_db)
):
    """Place an already approved order."""
    if authenticated.api_token.requires_approval:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This token cannot place orders. Use a user session after explicit approval.",
        )
    try:
        order = OrderService.place_confirmed_order(db, order_id, authenticated.user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return _order_response(db, order)


@router.get("/orders/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: str,
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db)
):
    """Get order by ID."""
    order = OrderService.get_order(db, order_id, current_user.id)
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")

    return _order_response(db, order)


@router.get("/orders/{order_id}/stream")
async def stream_order(
    order_id: str,
    current_user=Depends(get_current_user_from_header),
):
    """Stream real database status changes for an authenticated order."""

    async def event_stream():
        last_status = None
        elapsed = 0
        while elapsed < 300:
            db = open_app_session(current_user.id)
            try:
                order = OrderService.get_order(db, order_id, current_user.id)
                if not order:
                    yield f"data: {json.dumps({'type': 'error', 'message': 'Order not found'})}\n\n"
                    return
                if order.status != last_status:
                    response = _order_response(db, order)
                    yield (
                        "data: "
                        + json.dumps({
                            "type": "status",
                            "order": response.model_dump(mode="json"),
                        }, ensure_ascii=False)
                        + "\n\n"
                    )
                    last_status = order.status
                if order.status in {"DELIVERED", "CANCELLED"}:
                    return
            finally:
                try:
                    clear_rls_user(db)
                finally:
                    db.close()
            await asyncio.sleep(2)
            elapsed += 2

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.delete("/orders/{order_id}", response_model=OrderResponse)
def cancel_order(
    order_id: str,
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db)
):
    """Cancel order (before it's placed)."""
    try:
        order = OrderService.cancel_order(db, order_id, current_user.id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    return _order_response(db, order)


@router.get("/orders", response_model=list[OrderResponse])
def list_orders(
    status: str = None,
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db)
):
    """List user's orders."""
    orders = OrderService.list_orders(db, current_user.id, status)
    return [_order_response(db, order) for order in orders]
