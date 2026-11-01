import os
from types import SimpleNamespace
from unittest.mock import MagicMock

os.environ.setdefault("DATABASE_URL", "postgresql://localhost:5432/testdb")

from models.business import BranchType
from repos.business_repository import BusinessRepository


def test_get_user_businesses_groups_all_user_branches():
    business = SimpleNamespace(
        id=1,
        business_name="Yemahashua Multi Stores",
        rc_number="8856733",
        is_deleted=False,
    )
    head_office = SimpleNamespace(
        id=11,
        branch_type=BranchType.HeadOffice,
        address=None,
        lga_id=None,
        phone=None,
        email=None,
        is_deleted=False,
    )
    branches = [
        SimpleNamespace(
            id=branch_id,
            branch_type=BranchType.BranchOffice,
            address=f"Branch {branch_id}",
            lga_id=None,
            phone=None,
            email=None,
            is_deleted=False,
        )
        for branch_id in (12, 13, 14)
    ]

    query = MagicMock()
    query.join.return_value = query
    query.filter.return_value = query
    query.order_by.return_value = query
    query.all.return_value = [(business, head_office)] + [(business, branch) for branch in branches]
    session = MagicMock()
    session.query.return_value = query

    result = BusinessRepository(session).get_user_businesses(9)

    assert len(result) == 1
    assert result[0].business_name == "Yemahashua Multi Stores"
    assert result[0].rc_number == "8856733"
    assert len(result[0].branches) == 4
    assert result[0].branches[0].branch_type == BranchType.HeadOffice
    assert all(
        item.branch_type == BranchType.BranchOffice
        for item in result[0].branches[1:]
    )
    assert query.filter.call_count == 1
