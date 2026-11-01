"""add branch id to bundles

Revision ID: b2c4d6e8f0a1
Revises: a1b3c5d7e9f0
Create Date: 2026-10-25 23:50:18.282+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b2c4d6e8f0a1"
down_revision: Union[str, None] = "a1b3c5d7e9f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("service_bundle", sa.Column("branch_id", sa.Integer(), nullable=True))
    op.execute("UPDATE service_bundle SET branch_id = 1")
    op.create_foreign_key(
        "fk_service_bundle_branch_id_business_branch",
        "service_bundle",
        "business_branch",
        ["branch_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_service_bundle_branch_id_business_branch",
        "service_bundle",
        type_="foreignkey",
    )
    op.drop_column("service_bundle", "branch_id")
