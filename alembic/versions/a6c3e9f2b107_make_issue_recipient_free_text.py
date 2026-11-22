"""make blood bank issue recipient free text

Revision ID: a6c3e9f2b107
Revises: f8a2c6d1e903
Create Date: 2026-11-19 02:23:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a6c3e9f2b107"
down_revision: Union[str, None] = "f8a2c6d1e903"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


FOREIGN_KEY = "blood_bank_issues_received_by_fkey"


def upgrade() -> None:
    op.drop_constraint(FOREIGN_KEY, "blood_bank_issues", type_="foreignkey")
    op.alter_column(
        "blood_bank_issues",
        "received_by",
        existing_type=sa.Integer(),
        type_=sa.String(length=100),
        existing_nullable=True,
        postgresql_using="received_by::varchar(100)",
    )


def downgrade() -> None:
    bind = op.get_bind()
    invalid_recipients = bind.execute(
        sa.text(
            """
            SELECT COUNT(*)
            FROM blood_bank_issues
            WHERE received_by IS NOT NULL
              AND CASE
                    WHEN received_by ~ '^-?[0-9]+$'
                    THEN received_by::numeric NOT BETWEEN
                        -2147483648 AND 2147483647
                    ELSE TRUE
                  END
            """
        )
    ).scalar_one()
    if invalid_recipients:
        raise RuntimeError(
            "Cannot restore the blood bank issue recipient foreign key: "
            f"{invalid_recipients} recipient value(s) are not valid integer user IDs"
        )

    op.alter_column(
        "blood_bank_issues",
        "received_by",
        existing_type=sa.String(length=100),
        type_=sa.Integer(),
        existing_nullable=True,
        postgresql_using="received_by::integer",
    )
    op.create_foreign_key(
        FOREIGN_KEY,
        "blood_bank_issues",
        "users",
        ["received_by"],
        ["id"],
        ondelete="CASCADE",
    )
