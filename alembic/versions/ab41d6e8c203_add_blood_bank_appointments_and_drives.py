"""add blood bank appointments and donation drives

Revision ID: ab41d6e8c203
Revises: f1c6a9d2b430
Create Date: 2026-11-13 02:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "ab41d6e8c203"
down_revision: Union[str, None] = "f1c6a9d2b430"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


donation_type = postgresql.ENUM(
    "WHOLE_BLOOD",
    "PLATELETS_APHERESIS",
    "PLASMA_APHERESIS",
    "DOUBLE_RED_CELLS",
    name="donationtype",
    create_type=False,
)
donation_status = postgresql.ENUM(
    "STARTED",
    "COMPLETED",
    "ABORTED",
    "DISCARDED",
    name="donationstatus",
    create_type=False,
)


def upgrade() -> None:
    op.create_table(
        "blood_bank_donation_drives",
        sa.Column("drive_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("location", sa.String(length=200), nullable=False),
        sa.Column("start_time", sa.DateTime(), nullable=False),
        sa.Column("end_time", sa.DateTime(), nullable=False),
        sa.Column("target_units", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["branch_id"], ["blood_bank.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("drive_id"),
    )
    op.create_index(
        "ix_blood_bank_donation_drives_drive_id",
        "blood_bank_donation_drives",
        ["drive_id"],
        unique=False,
    )

    op.add_column(
        "blood_bank_donation",
        sa.Column("drive_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_blood_bank_donation_drive_id_blood_bank_donation_drives",
        "blood_bank_donation",
        "blood_bank_donation_drives",
        ["drive_id"],
        ["drive_id"],
        ondelete="CASCADE",
    )

    op.create_table(
        "bloodbank_appointments",
        sa.Column("appointment_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("donor_id", sa.Integer(), nullable=True),
        sa.Column("branch_id", sa.Integer(), nullable=True),
        sa.Column("drive_id", sa.Integer(), nullable=True),
        sa.Column("scheduled_at", sa.DateTime(), nullable=False),
        sa.Column("donation_type", donation_type, nullable=False),
        sa.Column("status", donation_status, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["branch_id"], ["blood_bank.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["donor_id"], ["blood_bank_donors.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["drive_id"],
            ["blood_bank_donation_drives.drive_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("appointment_id"),
    )
    op.create_index(
        "ix_bloodbank_appointments_appointment_id",
        "bloodbank_appointments",
        ["appointment_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_bloodbank_appointments_appointment_id",
        table_name="bloodbank_appointments",
    )
    op.drop_table("bloodbank_appointments")

    op.drop_constraint(
        "fk_blood_bank_donation_drive_id_blood_bank_donation_drives",
        "blood_bank_donation",
        type_="foreignkey",
    )
    op.drop_column("blood_bank_donation", "drive_id")

    op.drop_index(
        "ix_blood_bank_donation_drives_drive_id",
        table_name="blood_bank_donation_drives",
    )
    op.drop_table("blood_bank_donation_drives")
