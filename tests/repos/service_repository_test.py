import os
from datetime import date
from unittest.mock import MagicMock

os.environ.setdefault("DATABASE_URL", "postgresql://user:pass@localhost:5432/testdb")

from models.transaction import Transaction
from repos.services.service_repository import ServiceRepository


def test_get_all_service_bookings_filters_date_range_by_transaction_date():
    mock_session = MagicMock()
    query = MagicMock()
    query.options.return_value = query
    query.join.return_value = query
    query.filter.return_value = query
    query.order_by.return_value = query
    query.count.return_value = 0
    query.offset.return_value = query
    query.limit.return_value = query
    query.all.return_value = []
    mock_session.query.return_value = query

    repo = ServiceRepository(mock_session)

    result = repo.get_all_service_bookings(
        limit=20,
        skip=0,
        client_id=0,
        lab_id=0,
        start_date="2026-07-31",
        last_date="2026-08-30",
    )

    assert repo._parse_date_filter_value("2026-07-31") == date(2026, 7, 31)
    assert repo._parse_date_filter_value("2026-08-30") == date(2026, 8, 30)
    assert query.filter.call_args_list[0].args[0].left.compare(
        Transaction.__table__.c.transaction_date
    )
    assert result == {"data": [], "total": 0}


def test_transaction_date_default_is_evaluated_per_insert():
    default_arg = Transaction.__table__.c.transaction_date.default.arg

    assert callable(default_arg)
    assert not isinstance(default_arg, date)
    assert default_arg(None) == date.today()
