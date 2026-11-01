"""assign user groups to business branch one

Revision ID: 9b7e2c4a1d6f
Revises: 8a6d3f1c9b24
Create Date: 2026-10-31 20:07:01.991000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "9b7e2c4a1d6f"
down_revision: Union[str, None] = "8a6d3f1c9b24"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE user_group SET branch_id = 1")


def downgrade() -> None:
    op.execute("UPDATE user_group SET branch_id = NULL")
