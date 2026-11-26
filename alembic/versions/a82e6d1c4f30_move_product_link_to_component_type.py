"""move blood product association from units to component types

Revision ID: a82e6d1c4f30
Revises: 91c6e4a2b7d0
Create Date: 2026-11-23
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a82e6d1c4f30"
down_revision: Union[str, None] = "91c6e4a2b7d0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


OLD_FOREIGN_KEY = "fk_blood_bank_unit_product_id_product"
NEW_FOREIGN_KEY = "fk_blood_bank_component_types_product_id_product"


def upgrade() -> None:
    op.add_column(
        "blood_bank_component_types",
        sa.Column("product_id", sa.Integer(), nullable=True),
    )
    op.execute(sa.text("""
        UPDATE blood_bank_component_types AS component
        SET product_id = (
            SELECT MIN(unit.product_id)
            FROM blood_bank_unit AS unit
            WHERE unit.component_type_id = component.component_type_id
              AND unit.product_id IS NOT NULL
        )
    """))
    op.drop_constraint(OLD_FOREIGN_KEY, "blood_bank_unit", type_="foreignkey")
    op.drop_column("blood_bank_unit", "product_id")
    op.create_foreign_key(
        NEW_FOREIGN_KEY,
        "blood_bank_component_types",
        "product",
        ["product_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.add_column(
        "blood_bank_unit",
        sa.Column("product_id", sa.Integer(), nullable=True),
    )
    op.execute(sa.text("""
        UPDATE blood_bank_unit AS unit
        SET product_id = component.product_id
        FROM blood_bank_component_types AS component
        WHERE unit.component_type_id = component.component_type_id
    """))
    op.drop_constraint(NEW_FOREIGN_KEY, "blood_bank_component_types", type_="foreignkey")
    op.drop_column("blood_bank_component_types", "product_id")
    op.create_foreign_key(
        OLD_FOREIGN_KEY,
        "blood_bank_unit",
        "product",
        ["product_id"],
        ["id"],
        ondelete="CASCADE",
    )
