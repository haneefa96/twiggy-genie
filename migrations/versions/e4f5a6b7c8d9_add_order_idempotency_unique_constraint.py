"""Add database uniqueness for user idempotency keys

Revision ID: e4f5a6b7c8d9
Revises: d2e7b8c9f0a1
Create Date: 2026-12-26

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e4f5a6b7c8d9"
down_revision: Union[str, None] = "d2e7b8c9f0a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_orders_user_idempotency_key",
        "orders",
        ["user_id", "idempotency_key"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_orders_user_idempotency_key",
        "orders",
        type_="unique",
    )
