import os
from unittest.mock import MagicMock

os.environ.setdefault("DATABASE_URL", "postgresql://localhost:5432/testdb")

from models.product import Product
from repos.pharmacy.drug_repository import DrugRepository


def test_get_all_drugs_filters_by_product_branch_id():
    mock_session = MagicMock()
    query = MagicMock()
    query.join.return_value = query
    query.filter.return_value = query
    query.count.return_value = 0
    query.offset.return_value = query
    query.limit.return_value = query
    query.all.return_value = []
    mock_session.query.return_value = query

    repo = DrugRepository(mock_session)
    result = repo.get_all(branch_id=2)

    assert any(
        clause.compare(Product.branch_id == 2)
        for call in query.filter.call_args_list
        for clause in call.args
    )
    assert result == []
