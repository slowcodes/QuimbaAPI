import os
from unittest.mock import MagicMock

os.environ.setdefault("DATABASE_URL", "postgresql://localhost:5432/testdb")

from repos.consultation.consultant_repository import ConsultantRepository


def test_get_consultants_filters_by_specialist_user_branch():
    mock_session = MagicMock()
    query = MagicMock()
    query.filter.return_value = query
    query.offset.return_value = query
    query.limit.return_value = query
    query.all.return_value = []
    mock_session.query.return_value = query

    repo = ConsultantRepository(mock_session)
    result = repo.get_consultants(branch_id=12)

    query.filter.assert_called_once()
    filter_sql = str(query.filter.call_args.args[0])
    assert "consultant_specialist.user_id IN (SELECT" in filter_sql
    assert "business_user.user_id" in filter_sql
    assert "business_user.business_branch_id = :business_branch_id_1" in filter_sql
    assert result == []


def test_get_consultant_queue_filters_by_specialist_user_branch():
    mock_session = MagicMock()
    query = MagicMock()
    query.join.return_value = query
    query.filter.return_value = query
    query.options.return_value = query
    query.order_by.return_value = query
    query.all.return_value = []
    mock_session.query.return_value = query

    repo = ConsultantRepository(mock_session)
    result = repo.get_consultant_queue(status=None, branch_id=12)

    query.filter.assert_called_once()
    filter_sql = str(query.filter.call_args.args[0])
    assert "consultant_specialist.user_id IN (SELECT" in filter_sql
    assert "business_user.user_id" in filter_sql
    assert "business_user.business_branch_id = :business_branch_id_1" in filter_sql
    assert result == []
