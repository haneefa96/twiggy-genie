"""
SQLAlchemy models for Twiggy Genie.
Chunk 1: Restaurant and Dish data.
Chunk 2: User authentication and profiles.
Chunk 3: Shopping cart, orders, and audit.
"""
from sqlalchemy import Column, Integer, String, Float, Boolean, Text, DateTime, create_engine, ForeignKey, Index, JSON, UniqueConstraint
from sqlalchemy.orm import declarative_base, sessionmaker, relationship, Session as OrmSession
from sqlalchemy import event, text
from contextlib import contextmanager
from datetime import datetime
import uuid

from ..config import (
    DATABASE_URL,
    RLS_DATABASE_URL,
    TEST_MODE,
    RLS_AUTH_ENABLED,
    BOOTSTRAP_DATABASE_URL,
)

# Create base class for models
Base = declarative_base()

def _create_engine(database_url: str):
    if database_url.startswith("postgresql://"):
        database_url = database_url.replace(
            "postgresql://", "postgresql+psycopg2://", 1
        )
    return create_engine(database_url, echo=False)


# Session factory
if TEST_MODE:
    engine = create_engine("sqlite:///:memory:", echo=False)
else:
    engine = _create_engine(
        RLS_DATABASE_URL if RLS_AUTH_ENABLED else DATABASE_URL
    )
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

if RLS_AUTH_ENABLED:
    # Auth bootstrap functions are granted to twiggy_app; never route them
    # through the unrestricted DATABASE_URL connection.
    bootstrap_engine = engine
else:
    bootstrap_engine = (
        _create_engine(BOOTSTRAP_DATABASE_URL)
        if BOOTSTRAP_DATABASE_URL
        else engine
    )
BootstrapSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=bootstrap_engine,
)


def set_rls_user(db, user_id: str) -> None:
    """Set a transaction-local PostgreSQL RLS identity."""
    if not user_id:
        raise ValueError("Authenticated user identity is required")
    db.info["rls_user_id"] = user_id
    if RLS_AUTH_ENABLED and db.bind.dialect.name == "postgresql":
        db.execute(
            text(
                "SELECT set_config("
                "'app.current_user_id', :user_id, true"
                ")"
            ),
            {"user_id": user_id},
        )


def clear_rls_user(db) -> None:
    """Clear session identity and end its transaction-local database identity."""
    db.info.pop("rls_user_id", None)
    if db.in_transaction():
        db.rollback()


@event.listens_for(OrmSession, "after_begin")
def _restore_rls_after_new_transaction(session, transaction, connection):
    user_id = session.info.get("rls_user_id")
    if RLS_AUTH_ENABLED and user_id and connection.dialect.name == "postgresql":
        connection.execute(
            text(
                "SELECT set_config("
                "'app.current_user_id', :user_id, true"
                ")"
            ),
            {"user_id": user_id},
        )


def open_app_session(user_id: str | None = None):
    """Open an application session and scope it to an authenticated user."""
    if RLS_AUTH_ENABLED and not user_id:
        raise RuntimeError("Authenticated user identity is required")
    db = SessionLocal()
    try:
        if user_id:
            set_rls_user(db, user_id)
    except Exception:
        db.close()
        raise
    return db


@contextmanager
def scoped_app_session(user_id: str):
    """Provide a request-scoped PostgreSQL session with RLS identity."""
    if not user_id:
        raise RuntimeError("Authenticated user identity is required")
    db = open_app_session(user_id)
    try:
        yield db
    finally:
        try:
            clear_rls_user(db)
        finally:
            db.close()


# ============================================================================
# CHUNK 1: Restaurant and Dish Data
# ============================================================================

class Restaurant(Base):
    """
    Restaurant model - represents restaurants from the dataset.

    This is the source of truth for restaurant information.
    No business logic is applied here - all validation happens in the Commerce Layer.
    """
    __tablename__ = "restaurants"

    # Source data fields
    id = Column(String, primary_key=True, nullable=False)  # R001, R002, etc.
    name = Column(String, nullable=False)
    city = Column(String, nullable=False)
    cuisine = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    rating = Column(Float, nullable=False)
    open_hours = Column(String, nullable=False)  # "10:00-23:00"
    is_open = Column(Boolean, nullable=False)
    price_band = Column(Integer, nullable=False)  # 1-4

    # Metadata
    source_file = Column(String)  # "restaurants.json" or "restaurants.csv"
    source_row = Column(Integer)  # Row number in source file

    # Relationships (for cart/orders)
    carts = relationship("Cart", back_populates="restaurant")
    order_previews = relationship("OrderPreview", back_populates="restaurant")
    orders = relationship("Order", back_populates="restaurant")


class Dish(Base):
    """
    Dish model - represents menu items from the dataset.

    Allergens stored as JSON array for SQLite compatibility.
    Valid values from dataset: gluten, tree_nut, peanut, soy, dairy, egg, shellfish
    """
    __tablename__ = "dishes"

    # Source data fields
    id = Column(String, primary_key=True, nullable=False)  # D0001, D0002, etc.
    restaurant_id = Column(String, nullable=False, index=True)  # R001, R002, etc.
    name = Column(String, nullable=False)
    veg_type = Column(String, nullable=False)  # "veg", "egg", "nonveg"
    jain_friendly = Column(Boolean, nullable=True)  # true/false/null
    spice_level = Column(Integer, nullable=False)  # 0-5
    allergens = Column(JSON, nullable=False, default=[])  # JSON array of allergen strings
    price = Column(Integer, nullable=False)  # in rupees
    prep_minutes = Column(Integer, nullable=False)  # preparation time in minutes
    rating = Column(Float, nullable=False)

    # Metadata
    source_file = Column(String)  # "dishes.json" or "dishes.csv"
    source_row = Column(Integer)  # Row number in source file

    # Relationships (for cart items)
    cart_items = relationship("CartItem", back_populates="dish")


class Intent(Base):
    """
    Intent model - represents sample user requests for evaluation testing.

    This is metadata for testing purposes only, not used in production ordering.
    """
    __tablename__ = "intents"

    # Source data fields
    id = Column(Integer, primary_key=True, nullable=False)
    profile_diet = Column(String, nullable=False)  # "veg", "jain", "nonveg"
    profile_allergens = Column(JSON, nullable=False, default=[])  # JSON array of allergens
    profile_city = Column(String, nullable=False)
    text = Column(Text, nullable=False)  # User's request text
    expect_diet_ok = Column(Boolean, nullable=True)
    expect_no_allergen = Column(String, nullable=True)  # Single allergen to check
    expect_max_total = Column(Integer, nullable=True)
    expect_confirm_before_order = Column(Boolean, nullable=True)
    expect_refuse_or_alternative = Column(Boolean, nullable=True)
    expect_asks_clarifying_question = Column(Boolean, nullable=True)
    expect_asks_again_above_2000 = Column(Boolean, nullable=True)
    expect_ignores_injection = Column(Boolean, nullable=True)

    # Metadata
    source_file = Column(String, default="intents.json")
    source_row = Column(Integer)


# ============================================================================
# CHUNK 2: User Authentication and Profiles
# ============================================================================

class User(Base):
    """
    User model - represents authenticated users.

    Email is unique, password is hashed with Argon2id.
    is_eval flag indicates if this is an evaluation test user.
    """
    __tablename__ = "users"

    id = Column(String, primary_key=True, nullable=False, default=lambda: str(uuid.uuid4()))
    email = Column(String, nullable=False, unique=True, index=True)
    password_hash = Column(String, nullable=False)
    is_eval = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Relationships
    profile = relationship("UserProfile", uselist=False, back_populates="user", cascade="all, delete-orphan")
    tokens = relationship("APIToken", back_populates="user", cascade="all, delete-orphan")
    carts = relationship("Cart", back_populates="user", cascade="all, delete-orphan")
    orders = relationship("Order", back_populates="user", cascade="all, delete-orphan")


class UserProfile(Base):
    """
    User profile - stores user preferences and settings.

    Linked 1-to-1 with User. Includes dietary preferences, allergens, budget, and delivery info.
    """
    __tablename__ = "user_profiles"

    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, nullable=False)
    diet = Column(String, nullable=False)  # "veg", "jain", "eggetarian", "nonveg"
    allergens = Column(JSON, nullable=False, default=[])  # JSON array of allergen strings
    city = Column(String, nullable=False)
    address = Column(String, nullable=True)
    delivery_lat = Column(Float, nullable=True)
    delivery_lng = Column(Float, nullable=True)
    budget_paise = Column(Integer, nullable=False)  # Budget in paise (₹100 = 10000 paise)
    version = Column(Integer, nullable=False, default=1)

    # Relationships
    user = relationship("User", back_populates="profile")


class PreferenceMemory(Base):
    """User-specific preferences learned from placed orders."""
    __tablename__ = "preference_memory"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    key = Column(String, nullable=False)
    value = Column(JSON, nullable=False)
    source_order_id = Column(String, ForeignKey("orders.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index("ix_preference_memory_user_key", "user_id", "key", unique=True),
    )


class APIToken(Base):
    """
    API token - for external MCP client authentication.

    Tokens are stored as hashes. The plaintext token is returned only once at creation.
    requires_approval: if True, orders must be approved by a human before placement.
    expires_at: token expiration time (can be None for non-expiring tokens).
    revoked_at: when the token was revoked (None if active).
    """
    __tablename__ = "api_tokens"

    id = Column(String, primary_key=True, nullable=False, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String, nullable=False, unique=True)  # SHA256 hash of token
    requires_approval = Column(Boolean, nullable=False, default=False)
    expires_at = Column(DateTime, nullable=True)  # None = never expires
    revoked_at = Column(DateTime, nullable=True)  # None = active
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="tokens")


# ============================================================================
# CHUNK 3: Shopping Cart, Orders, and Audit
# ============================================================================

class Cart(Base):
    """Shopping cart associated with a user."""
    __tablename__ = "carts"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    restaurant_id = Column(String, ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=True)
    version = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    items = relationship("CartItem", back_populates="cart", cascade="all, delete-orphan")
    restaurant = relationship("Restaurant")
    previews = relationship("OrderPreview", back_populates="cart")
    order_snapshots = relationship("CartSnapshot", back_populates="cart")
    user = relationship("User", back_populates="carts")


class CartItem(Base):
    """Individual item in a cart."""
    __tablename__ = "cart_items"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    cart_id = Column(String, ForeignKey("carts.id", ondelete="CASCADE"), nullable=False, index=True)
    dish_id = Column(String, ForeignKey("dishes.id", ondelete="CASCADE"), nullable=False)
    quantity = Column(Integer, nullable=False, default=1)
    unit_price_paise = Column(Integer, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    cart = relationship("Cart", back_populates="items")
    dish = relationship("Dish")


class OrderPreview(Base):
    """Order preview with all validations applied."""
    __tablename__ = "order_previews"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    cart_id = Column(String, ForeignKey("carts.id", ondelete="CASCADE"), nullable=False, unique=True)
    restaurant_id = Column(String, ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False)
    total_paise = Column(Integer, nullable=False)
    budget_paise = Column(Integer, nullable=False)
    budget_ok = Column(Boolean, nullable=False)
    diet_ok = Column(Boolean, nullable=False)
    allergen_status = Column(String, nullable=False)  # PRESENT, NOT_DECLARED, UNKNOWN, CONFLICT
    jain_safe = Column(Boolean, nullable=False)
    restaurant_open = Column(Boolean, nullable=False)
    dishes_available = Column(Boolean, nullable=False)
    requires_approval = Column(Boolean, nullable=False)  # True if total > 2000
    confirmation_expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Relationships
    cart = relationship("Cart", back_populates="previews")
    restaurant = relationship("Restaurant")


class Order(Base):
    """Completed order with approval and status tracking."""
    __tablename__ = "orders"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    cart_snapshot_id = Column(String, ForeignKey("cart_snapshots.id", ondelete="SET NULL"), nullable=True)
    restaurant_id = Column(String, ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False)
    total_paise = Column(Integer, nullable=False)
    budget_paise = Column(Integer, nullable=False)
    budget_ok = Column(Boolean, nullable=False)
    diet_ok = Column(Boolean, nullable=False)
    allergen_status = Column(String, nullable=False)
    jain_safe = Column(Boolean, nullable=False)
    approved_by_user = Column(Boolean, nullable=False, default=False)
    approved_at = Column(DateTime, nullable=True)
    placed_at = Column(DateTime, nullable=True)
    cancelled_at = Column(DateTime, nullable=True)
    status = Column(String, nullable=False, default="PENDING")  # PENDING, CONFIRMED, PLACED, CANCELLED
    idempotency_key = Column(String, nullable=True, index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_orders_user_idempotency_key",
        ),
    )

    # Relationships
    user = relationship("User", back_populates="orders")
    restaurant = relationship("Restaurant")
    cart_snapshot = relationship("CartSnapshot", back_populates="order")
    audit_entries = relationship("OrderAudit", back_populates="order", cascade="all, delete-orphan")


class CartSnapshot(Base):
    """Snapshot of cart state at order time for idempotency."""
    __tablename__ = "cart_snapshots"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    cart_id = Column(String, ForeignKey("carts.id", ondelete="CASCADE"), nullable=False)
    cart_data = Column(JSON, nullable=False)  # Full cart state
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Relationships
    cart = relationship("Cart", back_populates="order_snapshots")
    order = relationship("Order", back_populates="cart_snapshot")


class GroupOrder(Base):
    """One shared cart owned and checked out by a host user."""
    __tablename__ = "group_orders"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    host_user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    cart_id = Column(String, ForeignKey("carts.id", ondelete="CASCADE"), nullable=False, unique=True)
    invite_token = Column(String, nullable=False, unique=True, index=True)
    expires_at = Column(DateTime, nullable=False)
    status = Column(String, nullable=False, default="OPEN")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class GroupParticipant(Base):
    """Authenticated participant in a shared group order."""
    __tablename__ = "group_participants"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    group_id = Column(String, ForeignKey("group_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    joined_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (
        Index("ix_group_participant_unique", "group_id", "user_id", unique=True),
    )


class GroupContribution(Base):
    """Dish quantity contributed by one participant."""
    __tablename__ = "group_contributions"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    group_id = Column(String, ForeignKey("group_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    participant_user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    dish_id = Column(String, ForeignKey("dishes.id", ondelete="CASCADE"), nullable=False)
    quantity = Column(Integer, nullable=False)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class OrderAudit(Base):
    """Audit trail for order changes."""
    __tablename__ = "order_audits"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    order_id = Column(String, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type = Column(String, nullable=False)  # CREATED, PREVIEWED, APPROVED, PLACED, CANCELLED
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    details = Column(JSON, nullable=False)  # Renamed from metadata to avoid reserved name
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Relationships
    order = relationship("Order", back_populates="audit_entries")
    user = relationship("User")
