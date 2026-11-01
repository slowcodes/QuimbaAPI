import os
from unittest.mock import MagicMock

os.environ.setdefault("DATABASE_URL", "******localhost:5432/testdb")

from models.services.service_cart import ClientServiceCart
from models.transaction import Transaction
from repos.services.service_cart_repository import ServiceCartRepository


def test_get_client_carts_filters_by_branch_id():
    mock_session = MagicMock()
    query = MagicMock()
    query.filter.return_value = query
    query.join.return_value = query
    query.offset.return_value = query
    query.limit.return_value = query
    query.all.return_value = []
    mock_session.query.return_value = query

    repo = ServiceCartRepository(mock_session)
    result = repo.get_client_carts(client_id=23, branch_id=12)

    query.join.assert_called_once()
    assert query.join.call_args.args[0] is Transaction
    assert query.join.call_args.args[1].compare(
        ClientServiceCart.transaction_id == Transaction.id
    )
    assert query.filter.call_args_list[1].args[0].compare(
        Transaction.business_branch_id == 12
    )
    assert result == []
