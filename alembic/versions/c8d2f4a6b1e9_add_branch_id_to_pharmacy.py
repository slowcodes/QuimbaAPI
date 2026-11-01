"""add branch id to pharmacy

Revision ID: c8d2f4a6b1e9
Revises: b2c4d6e8f0a1
Create Date: 2026-10-27 11:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c8d2f4a6b1e9"
down_revision: Union[str, None] = "b2c4d6e8f0a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("pharmacy", sa.Column("branch_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_pharmacy_branch_id_business_branch",
        "pharmacy",
        "business_branch",
        ["branch_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_pharmacy_branch_id_business_branch",
        "pharmacy",
        type_="foreignkey",
    )
    op.drop_column("pharmacy", "branch_id")
