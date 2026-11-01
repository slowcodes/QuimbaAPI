"""remove branch from service listing

Revision ID: a1b3c5d7e9f0
Revises: 9c2e4a7b1d6f
Create Date: 2026-10-24 05:44:17.294+01:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a1b3c5d7e9f0"
down_revision: Union[str, None] = "9c2e4a7b1d6f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint(
        "fk_service_listing_business_branch_id_business_branch",
        "service_listing",
        type_="foreignkey",
    )
    op.drop_column("service_listing", "business_branch_id")


def downgrade() -> None:
    op.add_column(
        "service_listing",
        sa.Column("business_branch_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_service_listing_business_branch_id_business_branch",
        "service_listing",
        "business_branch",
        ["business_branch_id"],
        ["id"],
        ondelete="CASCADE",
    )
