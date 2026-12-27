"""
Cart endpoints.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.schemas import CartResponse, CartItemCreateRequest, CartItemUpdateRequest
from backend.services.commerce_service import CartService
from backend.dependencies import get_db, get_current_user_from_header
from backend.database.models import CartItem

router = APIRouter(prefix="/api", tags=["carts"])


@router.post("/carts", response_model=CartResponse)
def create_cart(current_user=Depends(get_current_user_from_header), db: Session = Depends(get_db)):
    """Create a new cart for the authenticated user."""
    cart = CartService.create_cart(db, current_user.id)
    return CartResponse(
        id=cart.id,
        user_id=cart.user_id,
        restaurant_id=cart.restaurant_id,
        version=cart.version,
        created_at=cart.created_at,
        updated_at=cart.updated_at,
    )


@router.get("/carts/{cart_id}", response_model=CartResponse)
def get_cart(
    cart_id: str,
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db)
):
    """Get cart by ID."""
    cart = CartService.get_cart(db, cart_id)
    if not cart:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cart not found")

    if cart.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cart does not belong to user")

    return CartResponse(
        id=cart.id,
        user_id=cart.user_id,
        restaurant_id=cart.restaurant_id,
        version=cart.version,
        created_at=cart.created_at,
        updated_at=cart.updated_at,
    )


@router.post("/carts/{cart_id}/items", response_model=CartResponse)
def add_item_to_cart(
    cart_id: str,
    request: CartItemCreateRequest,
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db)
):
    """Add item to cart."""
    cart = CartService.get_cart(db, cart_id)
    if not cart:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cart not found")

    if cart.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cart does not belong to user")

    try:
        item = CartService.add_item(db, cart_id, request.dish_id, request.quantity)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    # Return updated cart
    cart_data = CartService.get_cart_with_items(db, cart_id)
    return CartResponse(
        id=cart_data["cart_id"],
        user_id=cart.user_id,
        restaurant_id=cart_data["restaurant_id"],
        version=cart_data["version"],
        created_at=cart.created_at,
        updated_at=cart.updated_at,
    )


@router.put("/carts/{cart_id}/items/{item_id}", response_model=CartResponse)
def update_cart_item_quantity(
    cart_id: str,
    item_id: str,
    request: CartItemUpdateRequest,
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db)
):
    """Update cart item quantity."""
    cart = CartService.get_cart(db, cart_id)
    if not cart:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cart not found")

    if cart.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cart does not belong to user")

    try:
        item = db.query(CartItem).filter(
            CartItem.id == item_id,
            CartItem.cart_id == cart_id,
        ).first()
        if not item:
            raise ValueError("Cart item not found")
        item = CartService.update_item_quantity(db, item_id, request.quantity)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    # Return updated cart
    cart_data = CartService.get_cart_with_items(db, cart_id)
    return CartResponse(
        id=cart_data["cart_id"],
        user_id=cart.user_id,
        restaurant_id=cart_data["restaurant_id"],
        version=cart_data["version"],
        created_at=cart.created_at,
        updated_at=cart.updated_at,
    )


@router.delete("/carts/{cart_id}/items/{item_id}", response_model=CartResponse)
def remove_cart_item(
    cart_id: str,
    item_id: str,
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db)
):
    """Remove item from cart."""
    cart = CartService.get_cart(db, cart_id)
    if not cart:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cart not found")

    if cart.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cart does not belong to user")

    try:
        item = db.query(CartItem).filter(
            CartItem.id == item_id,
            CartItem.cart_id == cart_id,
        ).first()
        if not item:
            raise ValueError("Cart item not found")
        CartService.remove_item(db, item_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    # Return updated cart
    cart_data = CartService.get_cart_with_items(db, cart_id)
    return CartResponse(
        id=cart_data["cart_id"],
        user_id=cart.user_id,
        restaurant_id=cart_data["restaurant_id"],
        version=cart_data["version"],
        created_at=cart.created_at,
        updated_at=cart.updated_at,
    )


@router.get("/carts/{cart_id}/details")
def get_cart_details(
    cart_id: str,
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db)
):
    """Get cart with full details including items and totals."""
    cart = CartService.get_cart(db, cart_id)
    if not cart:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cart not found")

    if cart.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cart does not belong to user")

    cart_data = CartService.get_cart_with_items(db, cart_id)
    return {
        **cart_data,
        "id": cart_data["cart_id"],
        "user_id": cart.user_id,
        "created_at": cart.created_at,
        "updated_at": cart.updated_at,
    }
