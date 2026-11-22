"""convert blood unit package to product package foreign key

Revision ID: 5b8e1d4c7a20
Revises: 3a7d9c1e5b42
Create Date: 2026-11-19 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "5b8e1d4c7a20"
down_revision: Union[str, None] = "3a7d9c1e5b42"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


FOREIGN_KEY = "fk_blood_bank_unit_product_package_product_package"


def upgrade() -> None:
    bind = op.get_bind()
    op.execute(
        sa.text(
            "ALTER TABLE blood_bank_unit "
            "ALTER COLUMN product_package DROP NOT NULL"
        )
    )
    column_type = bind.execute(
        sa.text(
            """
            SELECT data_type
            FROM information_schema.columns
            WHERE table_schema = current_schema()
              AND table_name = 'blood_bank_unit'
              AND column_name = 'product_package'
            """
        )
    ).scalar_one_or_none()

    if column_type in ("character varying", "text", "character"):
        op.execute(
            sa.text(
                f"ALTER TABLE blood_bank_unit DROP CONSTRAINT IF EXISTS {FOREIGN_KEY}"
            )
        )
        op.execute(
            sa.text(
                """
                ALTER TABLE blood_bank_unit
                ALTER COLUMN product_package TYPE integer
                USING CASE
                    WHEN product_package ~ '^[0-9]+$'
                    THEN product_package::integer
                    ELSE NULL
                END
                """
            )
        )
        op.execute(
            sa.text(
                """
                UPDATE blood_bank_unit AS unit
                SET product_package = NULL
                WHERE unit.product_package IS NOT NULL
                  AND NOT EXISTS (
                      SELECT 1 FROM product_package AS package
                      WHERE package.id = unit.product_package
                  )
                """
            )
        )

    foreign_key_exists = bind.execute(
        sa.text(
            """
            SELECT 1
            FROM pg_constraint
            WHERE conname = :constraint_name
              AND conrelid = 'blood_bank_unit'::regclass
            """
        ),
        {"constraint_name": FOREIGN_KEY},
    ).scalar_one_or_none()
    if not foreign_key_exists:
        op.create_foreign_key(
            FOREIGN_KEY,
            "blood_bank_unit",
            "product_package",
            ["product_package"],
            ["id"],
            ondelete="CASCADE",
        )


def downgrade() -> None:
    op.drop_constraint(FOREIGN_KEY, "blood_bank_unit", type_="foreignkey")
