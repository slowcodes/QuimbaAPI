"""add current packaging type enum values

Revision ID: 6d3a9f1c8b42
Revises: 5b8e1d4c7a20
Create Date: 2026-11-20
"""
from typing import Sequence, Union

from alembic import op


revision: str = "6d3a9f1c8b42"
down_revision: Union[str, None] = "5b8e1d4c7a20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # PackagingType grew after the PostgreSQL enum was first created.
    # Add all current labels idempotently so existing databases can catch up.
    for value in (
        "Cartoon",
        "Card",
        "Tablet",
        "Pack",
        "Capsule",
        "Can",
        "Bottle",
        "Patch",
        "Box",
        "Blister",
        "Sachet",
        "Strip",
        "Tube",
        "Jar",
        "Ampoule",
        "Vial",
        "Syringe",
        "Dropper",
        "Bag",
        "Pouch",
        "Spray",
        "Injector",
        "Cartridge",
        "Stick",
        "Tray",
        "Roll",
        "Bottle_Spray",
        "Bottle_Drop",
        "Dispenser",
        "Box_Set",
        "Kit",
    ):
        op.execute(f"ALTER TYPE packagingtype ADD VALUE IF NOT EXISTS '{value}'")


def downgrade() -> None:
    # PostgreSQL does not support removing enum values safely.
    pass
