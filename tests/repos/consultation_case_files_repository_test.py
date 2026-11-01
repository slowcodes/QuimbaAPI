import os
from unittest.mock import MagicMock

os.environ.setdefault("DATABASE_URL", "postgresql://localhost:5432/testdb")

from repos.consultation.consultation_repository import ConsultationsRepository


def test_get_consultation_case_files_filters_by_creator_branch():
    mock_session = MagicMock()
    query = MagicMock()
    query.select_from.return_value = query
    query.join.return_value = query
    query.options.return_value = query
    query.order_by.return_value = query
    query.filter.return_value = query
    query.offset.return_value = query
    query.limit.return_value = query
    query.all.return_value = []
    mock_session.query.return_value = query

    repo = ConsultationsRepository(mock_session)
    result = repo.get_consultation_case_files(
        limit=10, skip=0, case_status="Open", branch_id=2
    )

    filter_sql = " ".join(
        str(call.args[0]) for call in query.filter.call_args_list if call.args
    )
    assert "consultant_specialist.user_id IN (SELECT" in filter_sql
    assert "business_user.business_branch_id = :business_branch_id_1" in filter_sql
    assert result == []
