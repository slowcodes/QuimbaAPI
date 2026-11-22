"""add crossmatch unit compatibility and actor

Revision ID: e7c2a9b4d1f6
Revises: d4a6b8c2e1f7
Create Date: 2026-11-18 01:50:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e7c2a9b4d1f6"
down_revision: Union[str, None] = "d4a6b8c2e1f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


UNIT_FOREIGN_KEY = "fk_blood_bank_crossmatch_unit_id_blood_bank_unit"
PERFORMER_FOREIGN_KEY = "fk_blood_bank_crossmatch_performed_by_users"


def upgrade() -> None:
    existing_crossmatches = op.get_bind().execute(
        sa.text("SELECT COUNT(*) FROM blood_bank_crossmatch")
    ).scalar_one()
    if existing_crossmatches:
        raise RuntimeError(
            "Cannot add required crossmatch compatibility results: "
            f"{existing_crossmatches} existing crossmatch record(s) need "
            "an explicit is_compatible value before this migration"
        )

    op.add_column(
        "blood_bank_crossmatch",
        sa.Column("unit_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "blood_bank_crossmatch",
        sa.Column("is_compatible", sa.Boolean(), nullable=False),
    )
    op.add_column(
        "blood_bank_crossmatch",
        sa.Column("performed_by", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        UNIT_FOREIGN_KEY,
        "blood_bank_crossmatch",
        "blood_bank_unit",
        ["unit_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        PERFORMER_FOREIGN_KEY,
        "blood_bank_crossmatch",
        "users",
        ["performed_by"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        PERFORMER_FOREIGN_KEY,
        "blood_bank_crossmatch",
        type_="foreignkey",
    )
    op.drop_constraint(
        UNIT_FOREIGN_KEY,
        "blood_bank_crossmatch",
        type_="foreignkey",
    )
    op.drop_column("blood_bank_crossmatch", "performed_by")
    op.drop_column("blood_bank_crossmatch", "is_compatible")
    op.drop_column("blood_bank_crossmatch", "unit_id")
