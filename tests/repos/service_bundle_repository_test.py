import os
from unittest.mock import MagicMock

os.environ.setdefault("DATABASE_URL", "******localhost:5432/testdb")

from models.services.services import Bundles
from repos.services.service_bundle_repository import ServiceBundleRepository


def test_get_all_bundles_filters_by_branch_id():
    mock_session = MagicMock()
    query = MagicMock()
    query.filter.return_value = query
    query.count.return_value = 0
    query.offset.return_value = query
    query.limit.return_value = query
    query.all.return_value = []
    mock_session.query.return_value = query

    repo = ServiceBundleRepository(mock_session)
    result = repo.get_all_bundles(branch_id=12)

    query.filter.assert_called_once()
    assert query.filter.call_args.args[0].compare(Bundles.branch_id == 12)
    assert result == {"data": [], "total": 0}
