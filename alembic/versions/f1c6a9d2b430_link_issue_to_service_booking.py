"""link blood bank issue to service booking

Revision ID: f1c6a9d2b430
Revises: e3b7a91c4d26
Create Date: 2026-11-09 04:06:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = "f1c6a9d2b430"
down_revision: Union[str, None] = "e3b7a91c4d26"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


OLD_COLUMN = "transaction_id"
OLD_FK_NAME = "fk_blood_bank_issues_transaction_id_transaction"
NEW_COLUMN = "sales_service_id"
NEW_FK_NAME = "fk_blood_bank_issues_sales_service_id_service_booking"


def upgrade() -> None:
    op.add_column(
        "blood_bank_issues",
        sa.Column(NEW_COLUMN, sa.Integer(), nullable=True),
    )
    op.execute(
        """
        UPDATE blood_bank_issues AS issue
        SET sales_service_id = booking.id
        FROM service_booking AS booking
        WHERE booking.transaction_id = issue.transaction_id
        """
    )
    op.create_foreign_key(
        NEW_FK_NAME,
        "blood_bank_issues",
        "service_booking",
        [NEW_COLUMN],
        ["id"],
        ondelete="CASCADE",
    )
    op.execute(
        """
        DO $$
        DECLARE
            constraint_name text;
        BEGIN
            SELECT constraint_record.conname
            INTO constraint_name
            FROM pg_constraint AS constraint_record
            JOIN pg_attribute AS column_record
              ON column_record.attrelid = constraint_record.conrelid
             AND column_record.attnum = ANY(constraint_record.conkey)
            WHERE constraint_record.conrelid = 'blood_bank_issues'::regclass
              AND constraint_record.contype = 'f'
              AND column_record.attname = 'transaction_id';

            IF constraint_name IS NULL THEN
                RAISE EXCEPTION
                    'No foreign key found for blood_bank_issues.transaction_id';
            END IF;

            EXECUTE format(
                'ALTER TABLE blood_bank_issues DROP CONSTRAINT %I',
                constraint_name
            );
        END $$;
        """
    )
    op.drop_column("blood_bank_issues", OLD_COLUMN)


def downgrade() -> None:
    op.add_column(
        "blood_bank_issues",
        sa.Column(OLD_COLUMN, sa.BigInteger(), nullable=True),
    )
    op.execute(
        """
        UPDATE blood_bank_issues AS issue
        SET transaction_id = booking.transaction_id
        FROM service_booking AS booking
        WHERE booking.id = issue.sales_service_id
        """
    )
    op.create_foreign_key(
        OLD_FK_NAME,
        "blood_bank_issues",
        "transaction",
        [OLD_COLUMN],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint(NEW_FK_NAME, "blood_bank_issues", type_="foreignkey")
    op.drop_column("blood_bank_issues", NEW_COLUMN)
