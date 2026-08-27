"""seed notification and backup conf settings

Revision ID: c3d4e5f6a7b8
Revises: a7c4e9d2b6f1
Create Date: 2026-08-26 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, None] = "a7c4e9d2b6f1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column(
        "conf_setting",
        "parameter",
        existing_type=sa.String(length=30),
        type_=sa.String(length=50),
        existing_nullable=True,
    )
    op.execute(
        """
        INSERT INTO conf_setting (
            parameter,
            param_desc,
            data_type,
            param_value,
            ui_control_type,
            is_deleted
        )
        SELECT seed.parameter,
               seed.param_desc,
               seed.data_type::datatype,
               seed.param_value,
               seed.ui_control_type::uicontroltype,
               seed.is_deleted
        FROM (
            VALUES
                (
                    'Automatic_database_backup_time',
                    'Time to initiate automatic system backup',
                    'String',
                    '21:59',
                    'TextField',
                    false
                ),
                (
                    'Daily_transaction_recipient_email',
                    'Administrator email for daily transaction notification',
                    'String',
                    'neomedgroup@gmail.com',
                    'TextField',
                    false
                ),
                (
                    'Daily_transaction_report_time',
                    'Time to auto generate daily transaction report',
                    'String',
                    '21:55',
                    'TextField',
                    false
                )
        ) AS seed (
            parameter,
            param_desc,
            data_type,
            param_value,
            ui_control_type,
            is_deleted
        )
        WHERE NOT EXISTS (
            SELECT 1
            FROM conf_setting
            WHERE parameter = seed.parameter
        )
        """
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(
        """
        DELETE FROM conf_setting
        WHERE parameter IN (
            'Automatic_database_backup_time',
            'Daily_transaction_recipient_email',
            'Daily_transaction_report_time'
        )
          AND data_type = 'String'
          AND ui_control_type = 'TextField'
        """
    )
    op.alter_column(
        "conf_setting",
        "parameter",
        existing_type=sa.String(length=50),
        type_=sa.String(length=30),
        existing_nullable=True,
    )
