import os
from unittest.mock import MagicMock

os.environ.setdefault("DATABASE_URL", "postgresql://localhost:5432/testdb")

from models.pharmacy import Pharmacy
from repos.pharmacy.prescription_repository import PrescriptionRepository


def test_get_all_prescriptions_filters_by_pharmacy_branch_id():
    mock_session = MagicMock()
    query = MagicMock()
    query.join.return_value = query
    query.filter.return_value = query
    query.offset.return_value = query
    query.limit.return_value = query
    query.all.return_value = []
    mock_session.query.return_value = query

    repo = PrescriptionRepository(mock_session)
    result = repo.get_all(branch_id=2)

    assert any(
        clause.compare(Pharmacy.branch_id == 2)
        for call in query.filter.call_args_list
        for clause in call.args
    )
    assert result == []
