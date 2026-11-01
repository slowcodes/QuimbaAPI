"""add branch id to organization

Revision ID: d3e7a9c2f5b1
Revises: c8d2f4a6b1e9
Create Date: 2026-10-28 01:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d3e7a9c2f5b1"
down_revision: Union[str, None] = "c8d2f4a6b1e9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "organization",
        sa.Column("branch_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_organization_branch_id_business_branch",
        "organization",
        "business_branch",
        ["branch_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_organization_branch_id_business_branch",
        "organization",
        type_="foreignkey",
    )
    op.drop_column("organization", "branch_id")
