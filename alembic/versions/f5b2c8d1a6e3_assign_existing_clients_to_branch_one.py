"""assign existing clients to business branch one

Revision ID: f5b2c8d1a6e3
Revises: e4a1b7c9d2f6
Create Date: 2026-10-31 16:10:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "f5b2c8d1a6e3"
down_revision: Union[str, None] = "e4a1b7c9d2f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO business_client (client_id, business_branch_id, is_deleted)
        SELECT client.id, 1, FALSE
        FROM client
        WHERE NOT EXISTS (
            SELECT 1
            FROM business_client
            WHERE business_client.client_id = client.id
              AND business_client.business_branch_id = 1
        )
        """
    )


def downgrade() -> None:
    op.execute("DELETE FROM business_client WHERE business_branch_id = 1")
