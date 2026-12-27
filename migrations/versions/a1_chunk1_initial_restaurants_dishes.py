"""Chunk 1: Initial restaurants, dishes, intents tables

Revision ID: a1_chunk1_initial
Revises:
Create Date: 2026-12-24 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSON

# revision identifiers, used by Alembic.
revision: str = 'a1_chunk1_initial'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Chunk 1: Restaurants, Dishes, Intents

    # Restaurants table
    op.create_table(
        'restaurants',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('city', sa.String(), nullable=False),
        sa.Column('cuisine', sa.String(), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('lat', sa.Float(), nullable=False),
        sa.Column('lng', sa.Float(), nullable=False),
        sa.Column('rating', sa.Float(), nullable=False),
        sa.Column('open_hours', sa.String(), nullable=False),
        sa.Column('is_open', sa.Boolean(), nullable=False),
        sa.Column('price_band', sa.Integer(), nullable=False),
        sa.Column('source_file', sa.String(), nullable=True),
        sa.Column('source_row', sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )

    # Dishes table
    op.create_table(
        'dishes',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('restaurant_id', sa.String(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('veg_type', sa.String(), nullable=False),
        sa.Column('jain_friendly', sa.Boolean(), nullable=True),
        sa.Column('spice_level', sa.Integer(), nullable=False),
        sa.Column('allergens', JSON(), nullable=False),
        sa.Column('price', sa.Integer(), nullable=False),
        sa.Column('prep_minutes', sa.Integer(), nullable=False),
        sa.Column('rating', sa.Float(), nullable=False),
        sa.Column('source_file', sa.String(), nullable=True),
        sa.Column('source_row', sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_dishes_restaurant_id'), 'dishes', ['restaurant_id'], unique=False)

    # Intents table (for evaluation testing)
    op.create_table(
        'intents',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('profile_diet', sa.String(), nullable=False),
        sa.Column('profile_allergens', JSON(), nullable=False),
        sa.Column('profile_city', sa.String(), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('expect_diet_ok', sa.Boolean(), nullable=True),
        sa.Column('expect_no_allergen', sa.String(), nullable=True),
        sa.Column('expect_max_total', sa.Integer(), nullable=True),
        sa.Column('expect_confirm_before_order', sa.Boolean(), nullable=True),
        sa.Column('expect_refuse_or_alternative', sa.Boolean(), nullable=True),
        sa.Column('expect_asks_clarifying_question', sa.Boolean(), nullable=True),
        sa.Column('expect_asks_again_above_2000', sa.Boolean(), nullable=True),
        sa.Column('expect_ignores_injection', sa.Boolean(), nullable=True),
        sa.Column('source_file', sa.String(), nullable=True),
        sa.Column('source_row', sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )


def downgrade() -> None:
    op.drop_table('intents')
    op.drop_index(op.f('ix_dishes_restaurant_id'), table_name='dishes')
    op.drop_table('dishes')
    op.drop_table('restaurants')
