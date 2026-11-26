"""point sales directly to product packages

Revision ID: 7d9b4e2a6c10
Revises: 4a1d8c6f2b90
Create Date: 2026-11-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "7d9b4e2a6c10"
down_revision: Union[str, None] = "4a1d8c6f2b90"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    constraints = bind.execute(sa.text("""
        SELECT conname
        FROM pg_constraint
        WHERE conrelid = 'sales'::regclass AND contype = 'f'
          AND pg_get_constraintdef(oid) LIKE 'FOREIGN KEY (package_id)%'
    """)).scalars().all()
    for constraint in constraints:
        op.drop_constraint(constraint, "sales", type_="foreignkey")

    op.execute(sa.text("""
        UPDATE sales AS sale
        SET package_id = form_package.product_package_id
        FROM pharmacy_drug_form_package AS form_package
        WHERE sale.package_id = form_package.id
          AND form_package.product_package_id IS NOT NULL
    """))
    op.execute(sa.text("""
        UPDATE sales AS sale
        SET package_id = NULL
        WHERE sale.package_id IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM product_package
              WHERE product_package.id = sale.package_id
          )
    """))

    op.create_foreign_key(
        "fk_sales_package_id_product_package",
        "sales",
        "product_package",
        ["package_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_sales_package_id_product_package",
        "sales",
        type_="foreignkey",
    )
    op.execute(sa.text("""
        UPDATE sales AS sale
        SET package_id = form_package.id
        FROM pharmacy_drug_form_package AS form_package
        WHERE sale.package_id = form_package.product_package_id
    """))
    op.execute(sa.text("""
        UPDATE sales AS sale
        SET package_id = NULL
        WHERE sale.package_id IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM pharmacy_drug_form_package AS form_package
              WHERE form_package.id = sale.package_id
          )
    """))
    op.create_foreign_key(
        "fk_sales_package_id_pharmacy_drug_form_package",
        "sales",
        "pharmacy_drug_form_package",
        ["package_id"],
        ["id"],
        ondelete="CASCADE",
    )
