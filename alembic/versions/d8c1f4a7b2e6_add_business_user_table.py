"""add business user table

Revision ID: d8c1f4a7b2e6
Revises: c3d4e5f6a7b8
Create Date: 2026-10-21 00:56:52.691+01:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d8c1f4a7b2e6"
down_revision: Union[str, None] = "c3d4e5f6a7b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "business_registry",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("business_name", sa.String(length=100), nullable=False),
        sa.Column("rc_number", sa.String(length=15), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_business_registry_id"),
        "business_registry",
        ["id"],
        unique=False,
    )

    op.create_table(
        "business_branch",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("business_id", sa.Integer(), nullable=False),
        sa.Column("address", sa.String(length=100), nullable=True),
        sa.Column("lga_id", sa.Integer(), nullable=True),
        sa.Column("phone", sa.String(length=15), nullable=True),
        sa.Column("email", sa.String(length=100), nullable=True),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["business_id"], ["business_registry.id"]),
        sa.ForeignKeyConstraint(["lga_id"], ["lga.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_business_branch_id"),
        "business_branch",
        ["id"],
        unique=False,
    )

    op.create_table(
        "business_user",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("business_branch_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["business_branch_id"],
            ["business_branch.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_business_user_id"),
        "business_user",
        ["id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_business_user_id"), table_name="business_user")
    op.drop_table("business_user")
    op.drop_index(op.f("ix_business_branch_id"), table_name="business_branch")
    op.drop_table("business_branch")
    op.drop_index(op.f("ix_business_registry_id"), table_name="business_registry")
    op.drop_table("business_registry")
