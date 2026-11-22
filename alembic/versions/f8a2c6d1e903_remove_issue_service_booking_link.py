"""remove service booking link from blood bank issues

Revision ID: f8a2c6d1e903
Revises: e7c2a9b4d1f6
Create Date: 2026-11-19 02:15:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f8a2c6d1e903"
down_revision: Union[str, None] = "e7c2a9b4d1f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


FOREIGN_KEY = "fk_blood_bank_issues_sales_service_id_service_booking"


def upgrade() -> None:
    op.drop_constraint(FOREIGN_KEY, "blood_bank_issues", type_="foreignkey")
    op.drop_column("blood_bank_issues", "sales_service_id")


def downgrade() -> None:
    op.add_column(
        "blood_bank_issues",
        sa.Column("sales_service_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        FOREIGN_KEY,
        "blood_bank_issues",
        "service_booking",
        ["sales_service_id"],
        ["id"],
        ondelete="CASCADE",
    )
