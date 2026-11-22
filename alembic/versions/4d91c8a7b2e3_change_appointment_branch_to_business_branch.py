"""Change appointment branch reference to business branch

Revision ID: 4d91c8a7b2e3
Revises: ab41d6e8c203
Create Date: 2026-11-14 02:33:28.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "4d91c8a7b2e3"
down_revision: Union[str, None] = "ab41d6e8c203"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


OLD_CONSTRAINT = "bloodbank_appointments_branch_id_fkey"
NEW_CONSTRAINT = "fk_bloodbank_appointments_branch_id_business_branch"


def upgrade() -> None:
    bind = op.get_bind()
    unmapped_appointments = bind.execute(
        sa.text(
            """
            SELECT COUNT(*)
            FROM bloodbank_appointments AS appointment
            LEFT JOIN blood_bank AS bank
              ON bank.id = appointment.branch_id
            WHERE appointment.branch_id IS NOT NULL
              AND bank.business_branch_id IS NULL
            """
        )
    ).scalar_one()
    if unmapped_appointments:
        raise RuntimeError(
            "Cannot migrate appointment branch IDs: "
            f"{unmapped_appointments} appointment(s) have no linked business branch"
        )

    op.drop_constraint(
        OLD_CONSTRAINT,
        "bloodbank_appointments",
        type_="foreignkey",
    )
    op.execute(
        sa.text(
            """
            UPDATE bloodbank_appointments AS appointment
            SET branch_id = bank.business_branch_id
            FROM blood_bank AS bank
            WHERE bank.id = appointment.branch_id
            """
        )
    )
    op.create_foreign_key(
        NEW_CONSTRAINT,
        "bloodbank_appointments",
        "business_branch",
        ["branch_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    bind = op.get_bind()
    ambiguous_appointments = bind.execute(
        sa.text(
            """
            SELECT COUNT(*)
            FROM bloodbank_appointments AS appointment
            WHERE appointment.branch_id IS NOT NULL
              AND (
                SELECT COUNT(*)
                FROM blood_bank AS bank
                WHERE bank.business_branch_id = appointment.branch_id
              ) != 1
            """
        )
    ).scalar_one()
    if ambiguous_appointments:
        raise RuntimeError(
            "Cannot restore appointment branch IDs: "
            f"{ambiguous_appointments} appointment(s) do not map to exactly one blood bank"
        )

    op.drop_constraint(
        NEW_CONSTRAINT,
        "bloodbank_appointments",
        type_="foreignkey",
    )
    op.execute(
        sa.text(
            """
            UPDATE bloodbank_appointments AS appointment
            SET branch_id = bank.id
            FROM blood_bank AS bank
            WHERE bank.business_branch_id = appointment.branch_id
            """
        )
    )
    op.create_foreign_key(
        OLD_CONSTRAINT,
        "bloodbank_appointments",
        "blood_bank",
        ["branch_id"],
        ["id"],
        ondelete="CASCADE",
    )
