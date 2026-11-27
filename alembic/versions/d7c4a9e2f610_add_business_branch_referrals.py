"""add business branch referral links

Revision ID: d7c4a9e2f610
Revises: c4a8d1e6f290
Create Date: 2026-11-27
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d7c4a9e2f610"
down_revision: Union[str, None] = "c4a8d1e6f290"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "business_branch_referral",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("business_branch_id", sa.Integer(), nullable=False),
        sa.Column("referral_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["business_branch_id"], ["business_branch.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["referral_id"], ["client_referral.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "business_branch_id",
            "referral_id",
            name="uq_business_branch_referral_branch_referral",
        ),
    )
    op.create_index(
        op.f("ix_business_branch_referral_id"),
        "business_branch_referral",
        ["id"],
        unique=False,
    )
    op.execute(
        sa.text(
            """
            INSERT INTO business_branch_referral (business_branch_id, referral_id)
            SELECT 1, id
            FROM client_referral
            """
        )
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_business_branch_referral_id"),
        table_name="business_branch_referral",
    )
    op.drop_table("business_branch_referral")
