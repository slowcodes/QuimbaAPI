"""update client privacy settings model

Revision ID: a7c4e9d2b6f1
Revises: f2a7c8d9e1b0
Create Date: 2026-07-17 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a7c4e9d2b6f1"
down_revision: Union[str, None] = "f2a7c8d9e1b0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


privacy_setting_param_enum = sa.Enum(
    "is_age_private",
    "is_sex_private",
    "is_name_private",
    name="privacysettingparam",
)


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    privacy_setting_param_enum.create(bind, checkfirst=True)

    op.add_column(
        "client_privacy",
        sa.Column("setting_param", privacy_setting_param_enum, nullable=True),
    )
    op.add_column(
        "client_privacy",
        sa.Column("setting_value", sa.Boolean(), server_default=sa.false(), nullable=True),
    )

    op.execute(
        """
        INSERT INTO client_privacy (client_id, setting_param, setting_value)
        SELECT client_id, 'is_age_private'::privacysettingparam, COALESCE(is_age_privacy, false)
        FROM client_privacy
        WHERE setting_param IS NULL
        UNION ALL
        SELECT client_id, 'is_sex_private'::privacysettingparam, COALESCE(is_sex_privacy, false)
        FROM client_privacy
        WHERE setting_param IS NULL
        UNION ALL
        SELECT client_id, 'is_name_private'::privacysettingparam, COALESCE(is_name_privacy, false)
        FROM client_privacy
        WHERE setting_param IS NULL
        """
    )
    op.execute("DELETE FROM client_privacy WHERE setting_param IS NULL")

    op.drop_column("client_privacy", "is_others_privacy")
    op.drop_column("client_privacy", "is_name_privacy")
    op.drop_column("client_privacy", "is_sex_privacy")
    op.drop_column("client_privacy", "is_age_privacy")

    op.alter_column(
        "client_privacy",
        "setting_param",
        existing_type=privacy_setting_param_enum,
        nullable=False,
    )
    op.alter_column(
        "client_privacy",
        "setting_value",
        existing_type=sa.Boolean(),
        nullable=False,
        server_default=None,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.create_table(
        "_client_privacy_downgrade",
        sa.Column("client_id", sa.Integer(), nullable=True),
        sa.Column("is_age_privacy", sa.Boolean(), nullable=True),
        sa.Column("is_sex_privacy", sa.Boolean(), nullable=True),
        sa.Column("is_name_privacy", sa.Boolean(), nullable=True),
        sa.Column("is_others_privacy", sa.Boolean(), nullable=True),
    )
    op.execute(
        """
        INSERT INTO _client_privacy_downgrade (
            client_id,
            is_age_privacy,
            is_sex_privacy,
            is_name_privacy,
            is_others_privacy
        )
        SELECT
            client_id,
            BOOL_OR(CASE WHEN setting_param = 'is_age_private'::privacysettingparam THEN setting_value ELSE false END),
            BOOL_OR(CASE WHEN setting_param = 'is_sex_private'::privacysettingparam THEN setting_value ELSE false END),
            BOOL_OR(CASE WHEN setting_param = 'is_name_private'::privacysettingparam THEN setting_value ELSE false END),
            false
        FROM client_privacy
        GROUP BY client_id
        """
    )

    op.execute("DELETE FROM client_privacy")
    op.add_column(
        "client_privacy",
        sa.Column("is_age_privacy", sa.Boolean(), nullable=True),
    )
    op.add_column(
        "client_privacy",
        sa.Column("is_sex_privacy", sa.Boolean(), nullable=True),
    )
    op.add_column(
        "client_privacy",
        sa.Column("is_name_privacy", sa.Boolean(), nullable=True),
    )
    op.add_column(
        "client_privacy",
        sa.Column("is_others_privacy", sa.Boolean(), nullable=True),
    )
    op.drop_column("client_privacy", "setting_value")
    op.drop_column("client_privacy", "setting_param")

    op.execute(
        """
        INSERT INTO client_privacy (
            client_id,
            is_age_privacy,
            is_sex_privacy,
            is_name_privacy,
            is_others_privacy
        )
        SELECT
            client_id,
            COALESCE(is_age_privacy, false),
            COALESCE(is_sex_privacy, false),
            COALESCE(is_name_privacy, false),
            COALESCE(is_others_privacy, false)
        FROM _client_privacy_downgrade
        """
    )
    op.drop_table("_client_privacy_downgrade")
    privacy_setting_param_enum.drop(op.get_bind(), checkfirst=True)
