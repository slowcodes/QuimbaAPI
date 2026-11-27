"""add pharmacy branch drug inventory table

Revision ID: c4a8d1e6f290
Revises: f1c9a7d3e2b4
Create Date: 2026-11-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c4a8d1e6f290"
down_revision: Union[str, None] = "f1c9a7d3e2b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "pharmacy_branch_drug",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("pharmacy_id", sa.Integer(), nullable=True),
        sa.Column("drug_id", sa.Integer(), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=True),
        sa.Column("pharmacy_drug_form_package_id", sa.Integer(), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=True),
        sa.ForeignKeyConstraint(
            ["pharmacy_id"], ["pharmacy.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["drug_id"], ["pharmacy_drug.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["pharmacy_drug_form_package_id"],
            ["pharmacy_drug_form_package.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_pharmacy_branch_drug_id"),
        "pharmacy_branch_drug",
        ["id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_pharmacy_branch_drug_id"),
        table_name="pharmacy_branch_drug",
    )
    op.drop_table("pharmacy_branch_drug")
