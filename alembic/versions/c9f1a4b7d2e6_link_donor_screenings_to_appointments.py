"""link donor screenings to appointments

Revision ID: c9f1a4b7d2e6
Revises: b7e2c4a9d1f6
Create Date: 2026-11-15 23:30:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c9f1a4b7d2e6"
down_revision: Union[str, None] = "b7e2c4a9d1f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


OLD_FOREIGN_KEY = "blood_bank_donor_screenings_donation_id_fkey"
NEW_FOREIGN_KEY = "blood_bank_donor_screenings_appointment_id_fkey"


def upgrade() -> None:
    bind = op.get_bind()
    unmapped_screenings = bind.execute(
        sa.text(
            """
            SELECT COUNT(*)
            FROM blood_bank_donor_screenings AS screening
            JOIN blood_bank_donation AS donation
              ON donation.id = screening.donation_id
            WHERE screening.donation_id IS NOT NULL
              AND (
                SELECT COUNT(*)
                FROM bloodbank_appointments AS appointment
                WHERE appointment.donor_id = COALESCE(
                    screening.donor_id, donation.donor_id
                )
                  AND appointment.scheduled_at::date =
                      screening.screening_date::date
              ) != 1
            """
        )
    ).scalar_one()
    if unmapped_screenings:
        raise RuntimeError(
            "Cannot move donor screenings to appointments: "
            f"{unmapped_screenings} screening(s) do not have exactly one "
            "appointment for the same donor and date"
        )

    op.add_column(
        "blood_bank_donor_screenings",
        sa.Column("appointment_id", sa.Integer(), nullable=True),
    )
    op.execute(
        sa.text(
            """
            UPDATE blood_bank_donor_screenings AS screening
            SET appointment_id = (
                SELECT appointment.appointment_id
                FROM bloodbank_appointments AS appointment
                WHERE appointment.donor_id = COALESCE(
                    screening.donor_id,
                    (
                        SELECT donation.donor_id
                        FROM blood_bank_donation AS donation
                        WHERE donation.id = screening.donation_id
                    )
                )
                  AND appointment.scheduled_at::date =
                      screening.screening_date::date
            )
            WHERE screening.donation_id IS NOT NULL
            """
        )
    )
    op.drop_constraint(
        OLD_FOREIGN_KEY,
        "blood_bank_donor_screenings",
        type_="foreignkey",
    )
    op.drop_column("blood_bank_donor_screenings", "donation_id")
    op.create_foreign_key(
        NEW_FOREIGN_KEY,
        "blood_bank_donor_screenings",
        "bloodbank_appointments",
        ["appointment_id"],
        ["appointment_id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    bind = op.get_bind()
    unmapped_screenings = bind.execute(
        sa.text(
            """
            SELECT COUNT(*)
            FROM blood_bank_donor_screenings AS screening
            JOIN bloodbank_appointments AS appointment
              ON appointment.appointment_id = screening.appointment_id
            WHERE screening.appointment_id IS NOT NULL
              AND (
                SELECT COUNT(*)
                FROM blood_bank_donation AS donation
                WHERE donation.donor_id = appointment.donor_id
                  AND donation.collected_at::date =
                      appointment.scheduled_at::date
              ) != 1
            """
        )
    ).scalar_one()
    if unmapped_screenings:
        raise RuntimeError(
            "Cannot restore donor screening donation links: "
            f"{unmapped_screenings} screening(s) do not have exactly one "
            "donation for the same donor and date"
        )

    op.add_column(
        "blood_bank_donor_screenings",
        sa.Column("donation_id", sa.Integer(), nullable=True),
    )
    op.execute(
        sa.text(
            """
            UPDATE blood_bank_donor_screenings AS screening
            SET donation_id = (
                SELECT donation.id
                FROM blood_bank_donation AS donation
                JOIN bloodbank_appointments AS appointment
                  ON appointment.appointment_id = screening.appointment_id
                WHERE donation.donor_id = appointment.donor_id
                  AND donation.collected_at::date =
                      appointment.scheduled_at::date
            )
            WHERE screening.appointment_id IS NOT NULL
            """
        )
    )
    op.create_foreign_key(
        OLD_FOREIGN_KEY,
        "blood_bank_donor_screenings",
        "blood_bank_donation",
        ["donation_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint(
        NEW_FOREIGN_KEY,
        "blood_bank_donor_screenings",
        type_="foreignkey",
    )
    op.drop_column("blood_bank_donor_screenings", "appointment_id")
