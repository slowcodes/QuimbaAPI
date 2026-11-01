"""add branch id to user group

Revision ID: 8a6d3f1c9b24
Revises: f5b2c8d1a6e3
Create Date: 2026-10-31 18:41:25.444000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "8a6d3f1c9b24"
down_revision: Union[str, None] = "f5b2c8d1a6e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("user_group", sa.Column("branch_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_user_group_branch_id_business_branch",
        "user_group",
        "business_branch",
        ["branch_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_user_group_branch_id_business_branch",
        "user_group",
        type_="foreignkey",
    )
    op.drop_column("user_group", "branch_id")
