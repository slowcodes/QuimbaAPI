"""add indexes used by the blood-bank dashboard

Revision ID: f1c9a7d3e2b4
Revises: a82e6d1c4f30
Create Date: 2026-11-24 01:15:00.000000
"""
from typing import Sequence, Union

from alembic import op


revision: str = "f1c9a7d3e2b4"
down_revision: Union[str, None] = "a82e6d1c4f30"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_blood_bank_unit_dashboard",
        "blood_bank_unit",
        ["bank_id", "status", "expires_at", "is_deleted"],
    )
    op.create_index(
        "ix_blood_bank_request_dashboard",
        "blood_bank_request",
        ["status", "urgency_level", "requested_at", "is_deleted"],
    )
    op.create_index(
        "ix_blood_bank_donation_dashboard",
        "blood_bank_donation",
        ["status", "collected_at", "is_deleted"],
    )
    op.create_index(
        "ix_blood_bank_donors_dashboard",
        "blood_bank_donors",
        ["status", "is_deleted"],
    )


def downgrade() -> None:
    op.drop_index("ix_blood_bank_donors_dashboard", table_name="blood_bank_donors")
    op.drop_index(
        "ix_blood_bank_donation_dashboard", table_name="blood_bank_donation"
    )
    op.drop_index(
        "ix_blood_bank_request_dashboard", table_name="blood_bank_request"
    )
    op.drop_index("ix_blood_bank_unit_dashboard", table_name="blood_bank_unit")
