"""create blood bank tables

Revision ID: e3b7a91c4d26
Revises: d8a4c1f703be
Create Date: 2026-11-09 02:23:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "e3b7a91c4d26"
down_revision: Union[str, None] = "d8a4c1f703be"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


blood_group = postgresql.ENUM(
    "A", "B", "AB", "O", name="bloodgroup", create_type=False
)
rh_factor = postgresql.ENUM("POS", "NEG", name="rhfactor", create_type=False)
donation_type = postgresql.ENUM(
    "WHOLE_BLOOD",
    "PLATELETS_APHERESIS",
    "PLASMA_APHERESIS",
    "DOUBLE_RED_CELLS",
    name="donationtype",
    create_type=False,
)
donation_status = postgresql.ENUM(
    "STARTED", "COMPLETED", "ABORTED", "DISCARDED",
    name="donationstatus",
    create_type=False,
)
unit_status = postgresql.ENUM(
    "QUARANTINE",
    "AVAILABLE",
    "RESERVED",
    "ISSUED",
    "TRANSFUSED",
    "EXPIRED",
    "DISCARDED",
    "RETURNED",
    name="unitstatus",
    create_type=False,
)
urgency_level = postgresql.ENUM(
    "ROUTINE", "URGENT", "EMERGENCY", name="urgencylevel", create_type=False
)


def upgrade() -> None:
    bind = op.get_bind()
    for enum_type in (
        blood_group,
        rh_factor,
        donation_type,
        donation_status,
        unit_status,
        urgency_level,
    ):
        enum_type.create(bind, checkfirst=True)

    op.create_table(
        "blood_bank",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("location_description", sa.String(length=200), nullable=True),
        sa.Column("business_branch_id", sa.Integer(), nullable=True),
        sa.Column("equipment_type", sa.String(length=100), nullable=True),
        sa.Column("min_temp_c", sa.Integer(), nullable=False),
        sa.Column("max_temp_c", sa.Integer(), nullable=False),
        sa.Column("capacity_units", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("is_deleted", sa.Boolean(), nullable=True),
        sa.ForeignKeyConstraint(
            ["business_branch_id"],
            ["business_branch.id"],
            ondelete="cascade",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_blood_bank_id", "blood_bank", ["id"], unique=False)

    op.create_table(
        "blood_bank_component_types",
        sa.Column("component_type_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("shelf_life_days", sa.Integer(), nullable=False),
        sa.Column("storage_temp_min_c", sa.Integer(), nullable=False),
        sa.Column("storage_temp_max_c", sa.Integer(), nullable=False),
        sa.Column("default_volume_ml", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("component_type_id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index(
        "ix_blood_bank_component_types_component_type_id",
        "blood_bank_component_types",
        ["component_type_id"],
        unique=False,
    )

    op.create_table(
        "blood_bank_donors",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("client_id", sa.Integer(), nullable=True),
        sa.Column("blood_group", blood_group, nullable=False),
        sa.Column("rh_factor", rh_factor, nullable=False),
        sa.Column("status", donation_status, nullable=False),
        sa.Column("verified_bg_rh", sa.String(length=10), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=True),
        sa.ForeignKeyConstraint(["client_id"], ["client.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_blood_bank_donors_id", "blood_bank_donors", ["id"], unique=False)

    op.create_table(
        "blood_bank_request",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("client_id", sa.Integer(), nullable=True),
        sa.Column("blood_group", blood_group, nullable=False),
        sa.Column("rh_factor", rh_factor, nullable=False),
        sa.Column("requested_by", sa.Integer(), nullable=True),
        sa.Column("urgency_level", urgency_level, nullable=False),
        sa.Column("status", donation_status, nullable=False),
        sa.Column("clinical_indication", sa.String(length=200), nullable=True),
        sa.Column("requested_at", sa.DateTime(), nullable=False),
        sa.Column("needed_by", sa.DateTime(), nullable=False),
        sa.Column("is_deleted", sa.Boolean(), nullable=True),
        sa.ForeignKeyConstraint(["client_id"], ["client.id"], ondelete="cascade"),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_blood_bank_request_id", "blood_bank_request", ["id"], unique=False)

    op.create_table(
        "blood_bank_donation",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("donor_id", sa.Integer(), nullable=True),
        sa.Column("donation_type", donation_type, nullable=False),
        sa.Column("status", donation_status, nullable=False),
        sa.Column("collected_at", sa.DateTime(), nullable=False),
        sa.Column("volume_ml", sa.Integer(), nullable=False),
        sa.Column("test_booking_id", sa.Integer(), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=True),
        sa.ForeignKeyConstraint(
            ["donor_id"], ["blood_bank_donors.id"], ondelete="cascade"
        ),
        sa.ForeignKeyConstraint(
            ["test_booking_id"], ["service_booking.id"], ondelete="cascade"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_blood_bank_donation_id", "blood_bank_donation", ["id"], unique=False)

    op.create_table(
        "blood_bank_unit",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("blood_group", blood_group, nullable=False),
        sa.Column("rh_factor", rh_factor, nullable=False),
        sa.Column("volume_ml", sa.Integer(), nullable=False),
        sa.Column("status", unit_status, nullable=False),
        sa.Column("collected_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("donation_id", sa.Integer(), nullable=True),
        sa.Column("component_type_id", sa.Integer(), nullable=True),
        sa.Column("bank_id", sa.Integer(), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=True),
        sa.ForeignKeyConstraint(
            ["bank_id"], ["blood_bank.id"], ondelete="cascade"
        ),
        sa.ForeignKeyConstraint(
            ["component_type_id"],
            ["blood_bank_component_types.component_type_id"],
            ondelete="cascade",
        ),
        sa.ForeignKeyConstraint(
            ["donation_id"], ["blood_bank_donation.id"], ondelete="cascade"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_blood_bank_unit_id", "blood_bank_unit", ["id"], unique=False)

    op.create_table(
        "blood_request_items",
        sa.Column("item_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("request_id", sa.Integer(), nullable=True),
        sa.Column("component_type_id", sa.Integer(), nullable=True),
        sa.Column("abo_group", blood_group, nullable=False),
        sa.Column("rh_factor", rh_factor, nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("require_irradiated", sa.Boolean(), nullable=False),
        sa.Column("require_leukoreduced", sa.Boolean(), nullable=False),
        sa.Column("require_cmv_negative", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["component_type_id"],
            ["blood_bank_component_types.component_type_id"],
            ondelete="cascade",
        ),
        sa.ForeignKeyConstraint(
            ["request_id"], ["blood_bank_request.id"], ondelete="cascade"
        ),
        sa.PrimaryKeyConstraint("item_id"),
    )
    op.create_index("ix_blood_request_items_item_id", "blood_request_items", ["item_id"], unique=False)

    op.create_table(
        "blood_bank_temperature_logs",
        sa.Column("log_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("location_id", sa.Integer(), nullable=True),
        sa.Column("recorded_at", sa.DateTime(), nullable=False),
        sa.Column("temperature_c", sa.Numeric(precision=4, scale=1), nullable=False),
        sa.Column("is_excursion", sa.Boolean(), nullable=False),
        sa.Column("recorded_by", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["location_id"], ["blood_bank.id"], ondelete="cascade"),
        sa.ForeignKeyConstraint(["recorded_by"], ["users.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("log_id"),
    )
    op.create_index(
        "ix_blood_bank_temperature_logs_log_id",
        "blood_bank_temperature_logs",
        ["log_id"],
        unique=False,
    )

    op.create_table(
        "blood_bank_crossmatch",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("request_id", sa.Integer(), nullable=True),
        sa.Column("donor_id", sa.Integer(), nullable=True),
        sa.Column("recipient_id", sa.Integer(), nullable=True),
        sa.Column("performed_at", sa.DateTime(), nullable=False),
        sa.Column("method", sa.String(length=200), nullable=False),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=True),
        sa.ForeignKeyConstraint(
            ["donor_id"], ["blood_bank_donors.id"], ondelete="cascade"
        ),
        sa.ForeignKeyConstraint(["recipient_id"], ["client.id"], ondelete="cascade"),
        sa.ForeignKeyConstraint(
            ["request_id"], ["blood_bank_request.id"], ondelete="cascade"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_blood_bank_crossmatch_id", "blood_bank_crossmatch", ["id"], unique=False)

    op.create_table(
        "blood_bank_donor_screenings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("donor_id", sa.Integer(), nullable=True),
        sa.Column("screening_date", sa.DateTime(), nullable=False),
        sa.Column("donation_id", sa.Integer(), nullable=True),
        sa.Column("screened_by", sa.Integer(), nullable=True),
        sa.Column("screened_at", sa.DateTime(), nullable=False),
        sa.Column("is_eligible", sa.Boolean(), nullable=False),
        sa.Column("ineligible_reason", sa.String(length=200), nullable=True),
        sa.Column("vitals_checked", sa.Boolean(), nullable=False),
        sa.Column("is_deleted", sa.Boolean(), nullable=True),
        sa.ForeignKeyConstraint(
            ["donation_id"], ["blood_bank_donation.id"], ondelete="cascade"
        ),
        sa.ForeignKeyConstraint(
            ["donor_id"], ["blood_bank_donors.id"], ondelete="cascade"
        ),
        sa.ForeignKeyConstraint(["screened_by"], ["users.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_blood_bank_donor_screenings_id",
        "blood_bank_donor_screenings",
        ["id"],
        unique=False,
    )

    op.create_table(
        "blood_bank_issues",
        sa.Column("issue_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("request_id", sa.Integer(), nullable=True),
        sa.Column("issued_by", sa.Integer(), nullable=True),
        sa.Column("issued_at", sa.DateTime(), nullable=False),
        sa.Column("received_by", sa.Integer(), nullable=True),
        sa.Column("transport_temp_c", sa.Numeric(precision=4, scale=1), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("transaction_id", sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(
            ["issued_by"], ["users.id"], ondelete="cascade"
        ),
        sa.ForeignKeyConstraint(
            ["received_by"], ["users.id"], ondelete="cascade"
        ),
        sa.ForeignKeyConstraint(
            ["request_id"], ["blood_bank_request.id"], ondelete="cascade"
        ),
        sa.ForeignKeyConstraint(
            ["transaction_id"],
            ["transaction.id"],
            name="fk_blood_bank_issues_transaction_id_transaction",
            ondelete="cascade",
        ),
        sa.PrimaryKeyConstraint("issue_id"),
    )
    op.create_index("ix_blood_bank_issues_issue_id", "blood_bank_issues", ["issue_id"], unique=False)

    op.create_table(
        "blood_bank_stock_transfers",
        sa.Column("transfer_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("from_facility_id", sa.Integer(), nullable=True),
        sa.Column("to_facility_id", sa.Integer(), nullable=True),
        sa.Column("initiated_by", sa.Integer(), nullable=True),
        sa.Column("initiated_at", sa.DateTime(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("received_at", sa.DateTime(), nullable=True),
        sa.Column("received_by", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["from_facility_id"], ["blood_bank.id"], ondelete="cascade"
        ),
        sa.ForeignKeyConstraint(
            ["initiated_by"], ["users.id"], ondelete="cascade"
        ),
        sa.ForeignKeyConstraint(
            ["received_by"], ["users.id"], ondelete="cascade"
        ),
        sa.ForeignKeyConstraint(
            ["to_facility_id"], ["blood_bank.id"], ondelete="cascade"
        ),
        sa.PrimaryKeyConstraint("transfer_id"),
    )
    op.create_index(
        "ix_blood_bank_stock_transfers_transfer_id",
        "blood_bank_stock_transfers",
        ["transfer_id"],
        unique=False,
    )

    op.create_table(
        "blood_bank_issue_items",
        sa.Column("issue_item_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("issue_id", sa.Integer(), nullable=True),
        sa.Column("unit_id", sa.Integer(), nullable=True),
        sa.Column("returned_at", sa.DateTime(), nullable=True),
        sa.Column("return_reason", sa.String(length=200), nullable=True),
        sa.ForeignKeyConstraint(
            ["issue_id"], ["blood_bank_issues.issue_id"], ondelete="cascade"
        ),
        sa.ForeignKeyConstraint(
            ["unit_id"], ["blood_bank_unit.id"], ondelete="cascade"
        ),
        sa.PrimaryKeyConstraint("issue_item_id"),
    )
    op.create_index(
        "ix_blood_bank_issue_items_issue_item_id",
        "blood_bank_issue_items",
        ["issue_item_id"],
        unique=False,
    )

    op.create_table(
        "blood_bank_transfusions",
        sa.Column("transfusion_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("issue_item_id", sa.Integer(), nullable=True),
        sa.Column("patient_id", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("ended_at", sa.DateTime(), nullable=False),
        sa.Column("administered_by", sa.Integer(), nullable=True),
        sa.Column("outcome_notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["administered_by"], ["users.id"], ondelete="cascade"
        ),
        sa.ForeignKeyConstraint(
            ["issue_item_id"],
            ["blood_bank_issue_items.issue_item_id"],
            ondelete="cascade",
        ),
        sa.ForeignKeyConstraint(["patient_id"], ["client.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("transfusion_id"),
    )
    op.create_index(
        "ix_blood_bank_transfusions_transfusion_id",
        "blood_bank_transfusions",
        ["transfusion_id"],
        unique=False,
    )

    op.create_table(
        "blood_bank_transfusion_reactions",
        sa.Column("reaction_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("transfusion_id", sa.Integer(), nullable=True),
        sa.Column("reaction_type", sa.String(length=100), nullable=False),
        sa.Column("severity", sa.String(length=50), nullable=False),
        sa.Column("reported_at", sa.DateTime(), nullable=False),
        sa.Column("reported_by", sa.Integer(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("investigation_notes", sa.Text(), nullable=True),
        sa.Column("is_closed", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["reported_by"], ["users.id"], ondelete="cascade"
        ),
        sa.ForeignKeyConstraint(
            ["transfusion_id"],
            ["blood_bank_transfusions.transfusion_id"],
            ondelete="cascade",
        ),
        sa.PrimaryKeyConstraint("reaction_id"),
    )
    op.create_index(
        "ix_blood_bank_transfusion_reactions_reaction_id",
        "blood_bank_transfusion_reactions",
        ["reaction_id"],
        unique=False,
    )

    op.create_table(
        "blood_bank_stock_transfer_items",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("transfer_id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("unit_id", sa.Integer(), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(
            ["transfer_id"],
            ["blood_bank_stock_transfers.transfer_id"],
            ondelete="cascade",
        ),
        sa.ForeignKeyConstraint(
            ["unit_id"], ["blood_bank_unit.id"], ondelete="cascade"
        ),
        sa.PrimaryKeyConstraint("id", "transfer_id", "unit_id"),
    )
    op.create_index(
        "ix_blood_bank_stock_transfer_items_id",
        "blood_bank_stock_transfer_items",
        ["id"],
        unique=False,
    )

    op.create_table(
        "blood_bank_audit_log",
        sa.Column("audit_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("staff_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("table_name", sa.String(length=100), nullable=False),
        sa.Column("record_id", sa.Integer(), nullable=False),
        sa.Column("old_values", sa.Text(), nullable=True),
        sa.Column("new_values", sa.Text(), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("user_agent", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["staff_id"], ["users.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("audit_id"),
    )
    op.create_index(
        "ix_blood_bank_audit_log_audit_id",
        "blood_bank_audit_log",
        ["audit_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("blood_bank_audit_log")
    op.drop_index(
        "ix_blood_bank_stock_transfer_items_id",
        table_name="blood_bank_stock_transfer_items",
    )
    op.drop_table("blood_bank_stock_transfer_items")
    op.drop_index(
        "ix_blood_bank_transfusion_reactions_reaction_id",
        table_name="blood_bank_transfusion_reactions",
    )
    op.drop_table("blood_bank_transfusion_reactions")
    op.drop_index(
        "ix_blood_bank_transfusions_transfusion_id",
        table_name="blood_bank_transfusions",
    )
    op.drop_table("blood_bank_transfusions")
    op.drop_index(
        "ix_blood_bank_issue_items_issue_item_id",
        table_name="blood_bank_issue_items",
    )
    op.drop_table("blood_bank_issue_items")
    op.drop_index(
        "ix_blood_bank_stock_transfers_transfer_id",
        table_name="blood_bank_stock_transfers",
    )
    op.drop_table("blood_bank_stock_transfers")
    op.drop_index("ix_blood_bank_issues_issue_id", table_name="blood_bank_issues")
    op.drop_table("blood_bank_issues")
    op.drop_index(
        "ix_blood_bank_donor_screenings_id",
        table_name="blood_bank_donor_screenings",
    )
    op.drop_table("blood_bank_donor_screenings")
    op.drop_index(
        "ix_blood_bank_crossmatch_id", table_name="blood_bank_crossmatch"
    )
    op.drop_table("blood_bank_crossmatch")
    op.drop_index(
        "ix_blood_bank_temperature_logs_log_id",
        table_name="blood_bank_temperature_logs",
    )
    op.drop_table("blood_bank_temperature_logs")
    op.drop_index("ix_blood_request_items_item_id", table_name="blood_request_items")
    op.drop_table("blood_request_items")
    op.drop_index("ix_blood_bank_unit_id", table_name="blood_bank_unit")
    op.drop_table("blood_bank_unit")
    op.drop_index("ix_blood_bank_donation_id", table_name="blood_bank_donation")
    op.drop_table("blood_bank_donation")
    op.drop_index("ix_blood_bank_request_id", table_name="blood_bank_request")
    op.drop_table("blood_bank_request")
    op.drop_index("ix_blood_bank_donors_id", table_name="blood_bank_donors")
    op.drop_table("blood_bank_donors")
    op.drop_index(
        "ix_blood_bank_component_types_component_type_id",
        table_name="blood_bank_component_types",
    )
    op.drop_table("blood_bank_component_types")
    op.drop_index("ix_blood_bank_id", table_name="blood_bank")
    op.drop_table("blood_bank")

    for enum_type in (
        urgency_level,
        unit_status,
        donation_status,
        donation_type,
        rh_factor,
        blood_group,
    ):
        enum_type.drop(op.get_bind(), checkfirst=True)
