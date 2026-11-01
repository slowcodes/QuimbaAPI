"""add business branch links

Revision ID: 7a4c2d9e1b6f
Revises: 6c2f9a1d7e4b
Create Date: 2026-10-22 02:13:35.946+01:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "7a4c2d9e1b6f"
down_revision: Union[str, None] = "6c2f9a1d7e4b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "conf_setting",
        sa.Column("business_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_conf_setting_business_id_business_registry",
        "conf_setting",
        "business_registry",
        ["business_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.add_column(
        "product",
        sa.Column("branch_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_product_branch_id_business_branch",
        "product",
        "business_branch",
        ["branch_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.add_column(
        "service_listing",
        sa.Column("business_branch_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_service_listing_business_branch_id_business_branch",
        "service_listing",
        "business_branch",
        ["business_branch_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.add_column(
        "transaction",
        sa.Column("business_branch_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_transaction_business_branch_id_business_branch",
        "transaction",
        "business_branch",
        ["business_branch_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_transaction_business_branch_id_business_branch",
        "transaction",
        type_="foreignkey",
    )
    op.drop_column("transaction", "business_branch_id")

    op.drop_constraint(
        "fk_service_listing_business_branch_id_business_branch",
        "service_listing",
        type_="foreignkey",
    )
    op.drop_column("service_listing", "business_branch_id")

    op.drop_constraint(
        "fk_product_branch_id_business_branch",
        "product",
        type_="foreignkey",
    )
    op.drop_column("product", "branch_id")

    op.drop_constraint(
        "fk_conf_setting_business_id_business_registry",
        "conf_setting",
        type_="foreignkey",
    )
    op.drop_column("conf_setting", "business_id")
