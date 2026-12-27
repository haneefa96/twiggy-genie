"""
Pydantic schemas for request/response validation.
"""
from pydantic import BaseModel, EmailStr, Field, ConfigDict, model_validator
from datetime import datetime
from typing import Optional, List, Dict, Any
from enum import Enum


class Diet(str, Enum):
    """Diet preferences."""
    VEG = "veg"
    JAIN = "jain"
    EGGETARIAN = "eggetarian"
    NONVEG = "nonveg"


class Allergen(str, Enum):
    """Known allergens in dataset."""
    DAIRY = "dairy"
    EGG = "egg"
    GLUTEN = "gluten"
    PEANUT = "peanut"
    SHELLFISH = "shellfish"
    SOY = "soy"
    TREE_NUT = "tree_nut"


# ============================================================================
# Authentication Schemas
# ============================================================================

class UserSignupRequest(BaseModel):
    """User registration request."""
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)


class UserLoginRequest(BaseModel):
    """User login request."""
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    """User response (safe, no password hash)."""
    id: str
    email: str
    is_eval: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# Profile Schemas
# ============================================================================

class UserProfileRequest(BaseModel):
    """User profile update request."""
    diet: Diet
    allergens: List[str] = Field(default=[], max_length=20)
    city: str = Field(..., min_length=1, max_length=100)
    address: Optional[str] = Field(None, max_length=200)
    delivery_lat: Optional[float] = Field(None, ge=-90, le=90)
    delivery_lng: Optional[float] = Field(None, ge=-180, le=180)
    budget_paise: int = Field(..., gt=0, le=10000000)  # Max ₹100,000

    @model_validator(mode="after")
    def require_coordinate_pair(self):
        if (self.delivery_lat is None) != (self.delivery_lng is None):
            raise ValueError("delivery_lat and delivery_lng must be provided together")
        return self


class UserProfileResponse(BaseModel):
    """User profile response."""
    user_id: str
    diet: str
    allergens: List[str]
    city: str
    address: Optional[str]
    delivery_lat: Optional[float]
    delivery_lng: Optional[float]
    budget_paise: int
    version: int

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# Token Schemas
# ============================================================================

class APITokenCreateRequest(BaseModel):
    """Create new API token request."""
    name: Optional[str] = Field(None, max_length=100)  # Optional token name
    requires_approval: bool = False


class APITokenResponse(BaseModel):
    """API token response."""
    id: str
    token: Optional[str] = None  # Only returned on creation
    requires_approval: bool
    expires_at: Optional[datetime]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class APITokenListResponse(BaseModel):
    """List of API tokens (without plaintext token)."""
    id: str
    requires_approval: bool
    expires_at: Optional[datetime]
    revoked_at: Optional[datetime]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# Evaluation Token Schemas
# ============================================================================

class EvalTokenRequest(BaseModel):
    """Create evaluation token request."""
    diet: Diet
    allergens: List[str] = Field(default=[], max_length=20)
    city: str = Field(..., min_length=1, max_length=100)
    budget: int = Field(default=50000, gt=0, le=10000000)  # Default ₹500


class EvalTokenResponse(BaseModel):
    """Evaluation token response."""
    token: str
    user_id: str
    expires_at: datetime


# ============================================================================
# Cart Schemas (Chunk 3)
# ============================================================================

class CartResponse(BaseModel):
    """Cart response."""
    id: str
    user_id: str
    restaurant_id: Optional[str]
    version: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CartItemCreateRequest(BaseModel):
    """Request to add item to cart."""
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=100)


class CartItemUpdateRequest(BaseModel):
    """Request to update cart item quantity."""
    quantity: int = Field(..., ge=1, le=100)


# ============================================================================
# Order Schemas (Chunk 3)
# ============================================================================

class OrderPreviewResponse(BaseModel):
    """Order preview response."""
    id: str
    cart_id: str
    restaurant_id: str
    total_paise: int
    budget_paise: int
    budget_ok: bool
    diet_ok: bool
    allergen_status: str  # PRESENT, NOT_DECLARED, UNKNOWN, CONFLICT
    jain_safe: bool
    restaurant_open: bool
    dishes_available: bool
    requires_approval: bool
    confirmation_expires_at: datetime
    created_at: datetime
    can_proceed: bool = False
    issues: List[str] = Field(default=[], max_length=50)
    items: List["PreviewItemResponse"] = Field(default_factory=list)
    subtotal_paise: int = 0
    eta_minutes: Optional[int] = None
    eta_is_estimate: bool = False

    model_config = ConfigDict(from_attributes=True)


class OrderPlaceRequest(BaseModel):
    """Request to place order."""
    idempotency_key: Optional[str] = None


class PreviewItemResponse(BaseModel):
    dish_id: str
    dish_name: str
    quantity: int
    unit_price_paise: int
    total_paise: int


class OrderApprovalRequest(BaseModel):
    """Explicit acknowledgement for an order that exceeds the high-value threshold."""
    acknowledged_total_paise: Optional[int] = Field(None, gt=0)


class GenieChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = Field(None, min_length=1, max_length=128)


class GenieChatResponse(BaseModel):
    conversation_id: str
    message: str
    awaiting_confirmation: bool
    preview: Optional[Dict[str, Any]] = None
    order: Optional[Dict[str, Any]] = None
    tool_calls: int
    usage: Dict[str, int]


class VoiceSynthesisRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2500)
    language_code: str = Field(default="hi-IN", min_length=2, max_length=10)


class OrderItemResponse(BaseModel):
    """An item as recorded in the immutable order cart snapshot."""
    dish_id: str
    dish_name: Optional[str] = None
    quantity: int
    unit_price_paise: int
    total_paise: int


class OrderResponse(BaseModel):
    """Order response."""
    id: str
    user_id: str
    restaurant_id: str
    total_paise: int
    budget_paise: int
    budget_ok: bool
    diet_ok: bool
    allergen_status: str
    jain_safe: bool
    approved_by_user: bool
    approved_at: Optional[datetime]
    placed_at: Optional[datetime]
    cancelled_at: Optional[datetime]
    status: str  # PENDING, CONFIRMED, PLACED, CANCELLED
    created_at: datetime
    updated_at: datetime
    restaurant_name: Optional[str] = None
    items: List["OrderItemResponse"] = Field(default_factory=list)
    subtotal_paise: Optional[int] = None
    tax_paise: Optional[int] = None
    delivery_charge_paise: Optional[int] = None
    eta_minutes: Optional[int] = None
    eta_is_estimate: bool = False

    model_config = ConfigDict(from_attributes=True)
