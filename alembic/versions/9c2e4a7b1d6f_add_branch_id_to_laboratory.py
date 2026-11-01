"""add branch id to laboratory

Revision ID: 9c2e4a7b1d6f
Revises: 7a4c2d9e1b6f
Create Date: 2026-10-24 04:22:50.349+01:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "9c2e4a7b1d6f"
down_revision: Union[str, None] = "7a4c2d9e1b6f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("laboratory", sa.Column("branch_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_laboratory_branch_id_business_branch",
        "laboratory",
        "business_branch",
        ["branch_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_laboratory_branch_id_business_branch",
        "laboratory",
        type_="foreignkey",
    )
    op.drop_column("laboratory", "branch_id")
