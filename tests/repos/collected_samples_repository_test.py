import os
from unittest.mock import MagicMock

os.environ.setdefault("DATABASE_URL", "postgresql://localhost:5432/testdb")

from models.lab.lab import Laboratory
from repos.lab.sample_repository import CollectedSamplesRepository


def test_get_collected_samples_filters_by_laboratory_branch_id():
    mock_session = MagicMock()
    query = MagicMock()
    query.join.return_value = query
    query.filter.return_value = query
    query.order_by.return_value = query
    query.with_entities.return_value = query
    query.options.return_value = query
    query.offset.return_value = query
    query.limit.return_value = query
    query.scalar.return_value = 0
    query.all.return_value = []
    mock_session.query.return_value = query

    repo = CollectedSamplesRepository(mock_session)
    result = repo.get_collected_samples(branch_id=2)

    assert any(
        clause.compare(Laboratory.branch_id == 2)
        for call in query.filter.call_args_list
        for clause in call.args
    )
    assert result.total == 0
    assert result.data == []
