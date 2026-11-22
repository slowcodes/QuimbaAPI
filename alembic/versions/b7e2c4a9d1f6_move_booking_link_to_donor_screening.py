"""move service booking link to donor screening

Revision ID: b7e2c4a9d1f6
Revises: 4d91c8a7b2e3
Create Date: 2026-11-15 02:10:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b7e2c4a9d1f6"
down_revision: Union[str, None] = "4d91c8a7b2e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


OLD_FOREIGN_KEY = "blood_bank_donation_test_booking_id_fkey"
NEW_FOREIGN_KEY = (
    "fk_blood_bank_donor_screenings_test_booking_id_service_booking"
)


def upgrade() -> None:
    bind = op.get_bind()
    unmapped_bookings = bind.execute(
        sa.text(
            """
            SELECT COUNT(*)
            FROM blood_bank_donation AS donation
            WHERE donation.test_booking_id IS NOT NULL
              AND (
                SELECT COUNT(*)
                FROM blood_bank_donor_screenings AS screening
                WHERE screening.donation_id = donation.id
              ) != 1
            """
        )
    ).scalar_one()
    if unmapped_bookings:
        raise RuntimeError(
            "Cannot move service booking links to donor screenings: "
            f"{unmapped_bookings} donation(s) do not have exactly one screening"
        )

    op.add_column(
        "blood_bank_donor_screenings",
        sa.Column("test_booking_id", sa.Integer(), nullable=True),
    )
    op.execute(
        sa.text(
            """
            UPDATE blood_bank_donor_screenings AS screening
            SET test_booking_id = donation.test_booking_id
            FROM blood_bank_donation AS donation
            WHERE screening.donation_id = donation.id
              AND donation.test_booking_id IS NOT NULL
            """
        )
    )
    op.drop_constraint(
        OLD_FOREIGN_KEY,
        "blood_bank_donation",
        type_="foreignkey",
    )
    op.drop_column("blood_bank_donation", "test_booking_id")
    op.create_foreign_key(
        NEW_FOREIGN_KEY,
        "blood_bank_donor_screenings",
        "service_booking",
        ["test_booking_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    bind = op.get_bind()
    ambiguous_bookings = bind.execute(
        sa.text(
            """
            SELECT COUNT(*)
            FROM (
                SELECT screening.donation_id
                FROM blood_bank_donor_screenings AS screening
                WHERE screening.test_booking_id IS NOT NULL
                GROUP BY screening.donation_id
                HAVING screening.donation_id IS NULL
                    OR COUNT(DISTINCT screening.test_booking_id) > 1
            ) AS ambiguous
            """
        )
    ).scalar_one()
    if ambiguous_bookings:
        raise RuntimeError(
            "Cannot restore service booking links to donations: "
            f"{ambiguous_bookings} donation group(s) have ambiguous screening links"
        )

    op.add_column(
        "blood_bank_donation",
        sa.Column("test_booking_id", sa.Integer(), nullable=True),
    )
    op.execute(
        sa.text(
            """
            UPDATE blood_bank_donation AS donation
            SET test_booking_id = screening.test_booking_id
            FROM blood_bank_donor_screenings AS screening
            WHERE screening.donation_id = donation.id
              AND screening.test_booking_id IS NOT NULL
            """
        )
    )
    op.create_foreign_key(
        OLD_FOREIGN_KEY,
        "blood_bank_donation",
        "service_booking",
        ["test_booking_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint(
        NEW_FOREIGN_KEY,
        "blood_bank_donor_screenings",
        type_="foreignkey",
    )
    op.drop_column("blood_bank_donor_screenings", "test_booking_id")
