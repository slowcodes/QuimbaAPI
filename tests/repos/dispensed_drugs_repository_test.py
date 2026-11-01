import os
from unittest.mock import MagicMock

os.environ.setdefault("DATABASE_URL", "postgresql://localhost:5432/testdb")

from models.pharmacy import Pharmacy
from repos.pharmacy.dispensed_drugs import DispensedDrugRepository


def test_get_dispensed_prescription_filters_by_pharmacy_branch_id():
    mock_session = MagicMock()
    query = MagicMock()
    query.join.return_value = query
    query.filter.return_value = query
    query.distinct.return_value = query
    query.all.return_value = []
    mock_session.query.return_value = query

    repo = DispensedDrugRepository(mock_session)
    result = repo.get_dispensed_prescription(branch_id=2)

    query.filter.assert_called_once()
    assert query.filter.call_args.args[0].compare(Pharmacy.branch_id == 2)
    assert result == []
