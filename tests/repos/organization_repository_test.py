import os
from unittest.mock import MagicMock

os.environ.setdefault("DATABASE_URL", "postgresql://localhost:5432/testdb")

from dtos.people import OrgType
from models.pharmacy import Pharmacy
from repos.client.organization_repository import OrganizationRepository


def test_get_registered_orgs_filters_pharmacies_by_branch_id():
    mock_session = MagicMock()
    query = MagicMock()
    query.select_from.return_value = query
    query.join.return_value = query
    query.filter.return_value = query
    query.count.return_value = 0
    query.offset.return_value = query
    query.limit.return_value = query
    query.all.return_value = []
    mock_session.query.return_value = query

    repo = OrganizationRepository(mock_session)
    result = repo.get_registered_orgs(100, 0, OrgType.Pharmacy, branch_id=2)

    filters = [call.args[0] for call in query.filter.call_args_list]
    assert any(filter_clause.compare(Pharmacy.branch_id == 2) for filter_clause in filters)
    assert result == {"total": 0, "data": []}
