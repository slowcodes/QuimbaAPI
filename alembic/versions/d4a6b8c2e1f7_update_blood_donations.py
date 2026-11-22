"""update blood donations

Revision ID: d4a6b8c2e1f7
Revises: c9f1a4b7d2e6
Create Date: 2026-11-17 03:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d4a6b8c2e1f7"
down_revision: Union[str, None] = "c9f1a4b7d2e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


OLD_DONOR_FOREIGN_KEY = "blood_bank_donation_donor_id_fkey"
APPOINTMENT_FOREIGN_KEY = (
    "fk_blood_bank_donation_appointment_id_bloodbank_appointments"
)
COLLECTOR_FOREIGN_KEY = "fk_blood_bank_donation_collected_by_users"


def upgrade() -> None:
    bind = op.get_bind()
    unmapped_donations = bind.execute(
        sa.text(
            """
            SELECT COUNT(*)
            FROM blood_bank_donation AS donation
            WHERE donation.donor_id IS NULL
               OR (
                    SELECT COUNT(*)
                    FROM bloodbank_appointments AS appointment
                    WHERE appointment.donor_id = donation.donor_id
                      AND appointment.scheduled_at::date =
                          donation.collected_at::date
               ) != 1
               OR (
                    SELECT COUNT(DISTINCT screening.screened_by)
                    FROM blood_bank_donor_screenings AS screening
                    JOIN bloodbank_appointments AS appointment
                      ON appointment.appointment_id = screening.appointment_id
                    WHERE appointment.donor_id = donation.donor_id
                      AND appointment.scheduled_at::date =
                          donation.collected_at::date
                      AND screening.screened_by IS NOT NULL
               ) != 1
            """
        )
    ).scalar_one()
    if unmapped_donations:
        raise RuntimeError(
            "Cannot migrate blood donations: "
            f"{unmapped_donations} donation(s) lack one unambiguous "
            "donor/date appointment and screening user for the collector"
        )

    op.add_column(
        "blood_bank_donation",
        sa.Column("appointment_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "blood_bank_donation",
        sa.Column("collected_by", sa.Integer(), nullable=True),
    )
    op.add_column(
        "blood_bank_donation",
        sa.Column("bag_lot_number", sa.String(length=50), nullable=True),
    )
    op.add_column(
        "blood_bank_donation",
        sa.Column("adverse_reaction", sa.Boolean(), nullable=True),
    )
    op.add_column(
        "blood_bank_donation",
        sa.Column("reaction_notes", sa.String(length=200), nullable=True),
    )
    op.execute(
        sa.text(
            """
            UPDATE blood_bank_donation AS donation
            SET appointment_id = (
                    SELECT appointment.appointment_id
                    FROM bloodbank_appointments AS appointment
                    WHERE appointment.donor_id = donation.donor_id
                      AND appointment.scheduled_at::date =
                          donation.collected_at::date
                ),
                collected_by = (
                    SELECT screening.screened_by
                    FROM blood_bank_donor_screenings AS screening
                    JOIN bloodbank_appointments AS appointment
                      ON appointment.appointment_id = screening.appointment_id
                    WHERE appointment.donor_id = donation.donor_id
                      AND appointment.scheduled_at::date =
                          donation.collected_at::date
                      AND screening.screened_by IS NOT NULL
                    LIMIT 1
                ),
                bag_lot_number = 'LEGACY-BLOOD-' || donation.id::text
            """
        )
    )
    op.drop_constraint(
        OLD_DONOR_FOREIGN_KEY,
        "blood_bank_donation",
        type_="foreignkey",
    )
    op.drop_column("blood_bank_donation", "donor_id")
    op.alter_column(
        "blood_bank_donation",
        "collected_by",
        existing_type=sa.Integer(),
        nullable=False,
    )
    op.alter_column(
        "blood_bank_donation",
        "bag_lot_number",
        existing_type=sa.String(length=50),
        nullable=False,
    )
    op.create_foreign_key(
        APPOINTMENT_FOREIGN_KEY,
        "blood_bank_donation",
        "bloodbank_appointments",
        ["appointment_id"],
        ["appointment_id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        COLLECTOR_FOREIGN_KEY,
        "blood_bank_donation",
        "users",
        ["collected_by"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_unique_constraint(
        "uq_blood_bank_donation_bag_lot_number",
        "blood_bank_donation",
        ["bag_lot_number"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_blood_bank_donation_bag_lot_number",
        "blood_bank_donation",
        type_="unique",
    )
    op.drop_constraint(
        COLLECTOR_FOREIGN_KEY,
        "blood_bank_donation",
        type_="foreignkey",
    )
    op.drop_constraint(
        APPOINTMENT_FOREIGN_KEY,
        "blood_bank_donation",
        type_="foreignkey",
    )
    op.add_column(
        "blood_bank_donation",
        sa.Column("donor_id", sa.Integer(), nullable=True),
    )
    op.execute(
        sa.text(
            """
            UPDATE blood_bank_donation AS donation
            SET donor_id = appointment.donor_id
            FROM bloodbank_appointments AS appointment
            WHERE appointment.appointment_id = donation.appointment_id
            """
        )
    )
    op.create_foreign_key(
        OLD_DONOR_FOREIGN_KEY,
        "blood_bank_donation",
        "blood_bank_donors",
        ["donor_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_column("blood_bank_donation", "reaction_notes")
    op.drop_column("blood_bank_donation", "adverse_reaction")
    op.drop_column("blood_bank_donation", "bag_lot_number")
    op.drop_column("blood_bank_donation", "collected_by")
    op.drop_column("blood_bank_donation", "appointment_id")
