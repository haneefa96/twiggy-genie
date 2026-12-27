"""
SQLAlchemy models for Chunk 3: Shopping Cart, Orders, and Audit.
"""
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text, JSON
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid
from . import Base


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
    order = relationship("Order", back_populates="preview", uselist=False)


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

    # Relationships
    user = relationship("User", back_populates="orders")
    restaurant = relationship("Restaurant")
    preview = relationship("OrderPreview", back_populates="order", uselist=False)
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


class OrderAudit(Base):
    """Audit trail for order changes."""
    __tablename__ = "order_audits"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    order_id = Column(String, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type = Column(String, nullable=False)  # CREATED, PREVIEWED, APPROVED, PLACED, CANCELLED
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    metadata = Column(JSON, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Relationships
    order = relationship("Order", back_populates="audit_entries")
    user = relationship("User")
