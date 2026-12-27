"""Add shared group ordering models

Revision ID: d2e7b8c9f0a1
Revises: c5f6a1d2e3b4
Create Date: 2026-12-26

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d2e7b8c9f0a1"
down_revision: Union[str, None] = "c5f6a1d2e3b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "group_orders",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("host_user_id", sa.String(), nullable=False),
        sa.Column("cart_id", sa.String(), nullable=False),
        sa.Column("invite_token", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["cart_id"], ["carts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["host_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("cart_id"),
        sa.UniqueConstraint("invite_token"),
    )
    op.create_index("ix_group_orders_host_user_id", "group_orders", ["host_user_id"])
    op.create_index("ix_group_orders_invite_token", "group_orders", ["invite_token"], unique=True)

    op.create_table(
        "group_participants",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("group_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("joined_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["group_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_group_participants_group_id", "group_participants", ["group_id"])
    op.create_index("ix_group_participants_user_id", "group_participants", ["user_id"])
    op.create_index("ix_group_participant_unique", "group_participants", ["group_id", "user_id"], unique=True)

    op.create_table(
        "group_contributions",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("group_id", sa.String(), nullable=False),
        sa.Column("participant_user_id", sa.String(), nullable=False),
        sa.Column("dish_id", sa.String(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["dish_id"], ["dishes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["group_id"], ["group_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["participant_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_group_contributions_group_id", "group_contributions", ["group_id"])
    op.create_index("ix_group_contributions_participant_user_id", "group_contributions", ["participant_user_id"])


def downgrade() -> None:
    op.drop_index("ix_group_contributions_participant_user_id", table_name="group_contributions")
    op.drop_index("ix_group_contributions_group_id", table_name="group_contributions")
    op.drop_table("group_contributions")
    op.drop_index("ix_group_participant_unique", table_name="group_participants")
    op.drop_index("ix_group_participants_user_id", table_name="group_participants")
    op.drop_index("ix_group_participants_group_id", table_name="group_participants")
    op.drop_table("group_participants")
    op.drop_index("ix_group_orders_invite_token", table_name="group_orders")
    op.drop_index("ix_group_orders_host_user_id", table_name="group_orders")
    op.drop_table("group_orders")
