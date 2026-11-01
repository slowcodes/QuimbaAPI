"""seed Yemahashua Multi Stores and its user branches

Revision ID: 6c2f9a1d7e4b
Revises: 4e8a1c6f3b92
Create Date: 2026-10-21 01:55:58.865+01:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "6c2f9a1d7e4b"
down_revision: Union[str, None] = "4e8a1c6f3b92"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


BUSINESS_NAME = "Yemahashua Multi Stores"
RC_NUMBER = "RC5599039"
USERNAME = "nd_ekekwe"

BRANCHES = (
    ("HeadOffice", "Head Office (Sample)", "+2348000000001", "head-office@example.com"),
    ("BranchOffice", "Branch 1 (Sample)", "+2348000000002", "branch1@example.com"),
    ("BranchOffice", "Branch 2 (Sample)", "+2348000000003", "branch2@example.com"),
    ("BranchOffice", "Branch 3 (Sample)", "+2348000000004", "branch3@example.com"),
)


def upgrade() -> None:
    op.execute(
        """
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM users WHERE username = 'nd_ekekwe') THEN
                    RAISE EXCEPTION 'Cannot register business: user nd_ekekwe does not exist';
                END IF;
                IF EXISTS (
                    SELECT 1
                    FROM business_registry
                    WHERE rc_number = 'RC5599039'
                      AND business_name <> 'Yemahashua Multi Stores'
                ) THEN
                    RAISE EXCEPTION 'RC number RC5599039 is already assigned to a different business';
                END IF;
            END
            $$;
        """
    )

    op.execute(
        sa.text(
            """
            INSERT INTO business_registry (business_name, rc_number, deleted_at)
            SELECT :business_name, :rc_number, NULL
            WHERE NOT EXISTS (
                SELECT 1 FROM business_registry WHERE rc_number = :rc_number
            )
            """
        ).bindparams(business_name=BUSINESS_NAME, rc_number=RC_NUMBER)
    )

    for branch_type, address, phone, email in BRANCHES:
        op.execute(
            sa.text(
                """
                INSERT INTO business_branch (
                    business_id, branch_type, address, phone, email, deleted_at
                )
                SELECT
                    business.id,
                    CAST(:branch_type AS branchtype),
                    :address,
                    :phone,
                    :email,
                    NULL
                FROM business_registry AS business
                WHERE business.rc_number = :rc_number
                  AND NOT EXISTS (
                      SELECT 1
                      FROM business_branch AS branch
                      WHERE branch.business_id = business.id
                        AND branch.branch_type = CAST(:branch_type AS branchtype)
                        AND branch.address = :address
                  )
                """
            ).bindparams(
                branch_type=branch_type,
                address=address,
                phone=phone,
                email=email,
                rc_number=RC_NUMBER,
            )
        )

    op.execute(
        sa.text(
            """
            INSERT INTO business_user (user_id, business_branch_id)
            SELECT users.id, branch.id
            FROM users
            JOIN business_registry AS business
              ON business.rc_number = :rc_number
            JOIN business_branch AS branch
              ON branch.business_id = business.id
            WHERE users.username = :username
              AND NOT EXISTS (
                  SELECT 1
                  FROM business_user AS association
                  WHERE association.user_id = users.id
                    AND association.business_branch_id = branch.id
              )
            """
        ).bindparams(username=USERNAME, rc_number=RC_NUMBER)
    )


def downgrade() -> None:
    for _branch_type, address, _phone, _email in BRANCHES:
        op.execute(
            sa.text(
                """
                DELETE FROM business_user AS association
                USING users, business_registry AS business, business_branch AS branch
                WHERE association.user_id = users.id
                  AND association.business_branch_id = branch.id
                  AND branch.business_id = business.id
                  AND users.username = :username
                  AND business.rc_number = :rc_number
                  AND branch.address = :address
                """
            ).bindparams(username=USERNAME, rc_number=RC_NUMBER, address=address)
        )
        op.execute(
            sa.text(
                """
                DELETE FROM business_branch AS branch
                USING business_registry AS business
                WHERE branch.business_id = business.id
                  AND business.rc_number = :rc_number
                  AND branch.address = :address
                """
            ).bindparams(rc_number=RC_NUMBER, address=address)
        )
