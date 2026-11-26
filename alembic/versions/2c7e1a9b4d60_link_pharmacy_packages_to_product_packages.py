"""link pharmacy drug form packages to product packages

Revision ID: 2c7e1a9b4d60
Revises: a6c3e9f2b107
Create Date: 2026-11-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "2c7e1a9b4d60"
down_revision: Union[str, None] = "a6c3e9f2b107"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "pharmacy_drug_form_package",
        sa.Column("product_package_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_pharmacy_drug_form_package_product_package_id",
        "pharmacy_drug_form_package",
        "product_package",
        ["product_package_id"],
        ["id"],
        ondelete="CASCADE",
    )

    # Reuse a matching package already owned by the drug's product.
    op.execute(sa.text("""
        UPDATE pharmacy_drug_form_package AS form_package
        SET product_package_id = product_package.id
        FROM pharmacy_drug_form AS form
        JOIN pharmacy_drug AS drug ON drug.id = form.drug_id
        JOIN product_package AS product_package
          ON product_package.product_id = drug.product_id
        WHERE form.id = form_package.form_id
          AND product_package.package_container = form_package.package_container
          AND product_package.sales_price_code_id IS NOT DISTINCT FROM form_package.sales_price_code_id
    """))

    # Preserve legacy form packages for products that did not already have a
    # matching ProductPackage row.
    op.execute(sa.text("""
        INSERT INTO product_package (product_id, package_container, sales_price_code_id)
        SELECT drug.product_id, form_package.package_container,
               form_package.sales_price_code_id
        FROM pharmacy_drug_form_package AS form_package
        JOIN pharmacy_drug_form AS form ON form.id = form_package.form_id
        JOIN pharmacy_drug AS drug ON drug.id = form.drug_id
        WHERE form_package.product_package_id IS NULL
    """))
    op.execute(sa.text("""
        UPDATE pharmacy_drug_form_package AS form_package
        SET product_package_id = product_package.id
        FROM pharmacy_drug_form AS form
        JOIN pharmacy_drug AS drug ON drug.id = form.drug_id
        JOIN product_package AS product_package
          ON product_package.product_id = drug.product_id
        WHERE form.id = form_package.form_id
          AND form_package.product_package_id IS NULL
          AND product_package.package_container = form_package.package_container
          AND product_package.sales_price_code_id IS NOT DISTINCT FROM form_package.sales_price_code_id
    """))

    # Sales now references the pharmacy/form association rather than the
    # product package. Replace whichever old FK constraint was generated.
    bind = op.get_bind()
    op.execute(sa.text("""
        UPDATE sales AS sale
        SET package_id = form_package.id
        FROM pharmacy_drug_form_package AS form_package
        WHERE sale.package_id = form_package.product_package_id
    """))
    constraints = bind.execute(sa.text("""
        SELECT conname
        FROM pg_constraint
        WHERE conrelid = 'sales'::regclass AND contype = 'f'
          AND pg_get_constraintdef(oid) LIKE 'FOREIGN KEY (package_id)%'
    """)).scalars().all()
    for constraint in constraints:
        op.drop_constraint(constraint, "sales", type_="foreignkey")
    op.create_foreign_key(
        "fk_sales_package_id_pharmacy_drug_form_package",
        "sales",
        "pharmacy_drug_form_package",
        ["package_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_sales_package_id_pharmacy_drug_form_package",
        "sales",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "sales_package_id_fkey",
        "sales",
        "product_package",
        ["package_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint(
        "fk_pharmacy_drug_form_package_product_package_id",
        "pharmacy_drug_form_package",
        type_="foreignkey",
    )
    op.drop_column("pharmacy_drug_form_package", "product_package_id")
