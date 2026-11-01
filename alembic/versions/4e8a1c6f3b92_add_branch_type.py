"""add branch type

Revision ID: 4e8a1c6f3b92
Revises: d8c1f4a7b2e6
Create Date: 2026-10-21 01:12:17.427+01:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "4e8a1c6f3b92"
down_revision: Union[str, None] = "d8c1f4a7b2e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


branch_type = postgresql.ENUM(
    "HeadOffice",
    "BranchOffice",
    name="branchtype",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    branch_type.create(bind, checkfirst=True)
    op.add_column(
        "business_branch",
        sa.Column("branch_type", branch_type, nullable=True),
    )
    op.execute(
        "UPDATE business_branch SET branch_type = 'BranchOffice' WHERE branch_type IS NULL"
    )
    op.alter_column("business_branch", "branch_type", nullable=False)


def downgrade() -> None:
    op.drop_column("business_branch", "branch_type")
    branch_type.drop(op.get_bind(), checkfirst=True)
