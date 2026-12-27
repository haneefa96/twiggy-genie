"""Typed MCP tool result schemas."""
from typing import List, Optional

from pydantic import BaseModel, Field


class RestaurantResult(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int


class RestaurantSearchResult(BaseModel):
    restaurants: List[RestaurantResult]
    count: int


class DishResult(BaseModel):
    id: str
    name: str
    price: int
    veg_type: str
    jain_friendly: Optional[bool]
    spice_level: int
    allergens: List[str]
    prep_minutes: int
    rating: float


class MenuResult(BaseModel):
    restaurant_id: str
    restaurant_name: str
    is_open: bool
    dishes: List[DishResult]
    count: int


class AddToCartResult(BaseModel):
    cart_id: str
    cart_item_id: str
    dish_id: str
    dish_name: str
    quantity: int
    unit_price_paise: int
    total_paise: int
    restaurant_id: str


class CartItemResult(BaseModel):
    item_id: str
    dish_id: str
    dish_name: str
    quantity: int
    unit_price_paise: int
    total_paise: int


class CartResult(BaseModel):
    cart_id: Optional[str]
    restaurant_id: Optional[str]
    items: List[CartItemResult]
    subtotal_paise: int
    estimated_tax_paise: int
    total_paise: int
    version: int


class OrderPreviewResult(BaseModel):
    preview_id: str
    restaurant_id: str
    restaurant_name: str
    total_paise: int
    budget_paise: int
    budget_ok: bool
    diet_ok: bool
    allergen_status: str
    jain_safe: bool
    restaurant_open: bool
    items_available: bool
    requires_approval: bool
    can_proceed: bool
    confirmation_expires_at: str
    issues: List[str]
    items: List[CartItemResult] = Field(default_factory=list)
    subtotal_paise: int = 0
    eta_minutes: Optional[int] = None
    eta_is_estimate: bool = False


class PlaceOrderResult(BaseModel):
    order_id: str
    status: str
    total_paise: int
    created_at: str
    requires_approval: bool
    message: str


class TrackOrderResult(BaseModel):
    order_id: str
    status: str
    total_paise: int
    budget_ok: bool
    diet_ok: bool
    allergen_status: str
    created_at: str
    confirmed_at: Optional[str]
    placed_at: Optional[str]
    cancelled_at: Optional[str]


class CancelOrderResult(BaseModel):
    order_id: str
    status: str
    cancelled_at: str
    message: str
