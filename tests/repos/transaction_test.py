import os
from unittest.mock import MagicMock
from datetime import date, datetime

os.environ.setdefault("DATABASE_URL", "postgresql://user:pass@localhost:5432/testdb")

from dtos.lab import DateFilterDTO
from dtos.transaction import TransactionPackageDTO
from models.transaction import PackageTransaction, Transaction, TransactionType
from repos.transaction_repository import TransactionRepository


def test_create_transaction_package():
    # Arrange
    mock_session = MagicMock()
    service = TransactionRepository(db_session=mock_session)

    dto_input = TransactionPackageDTO(transaction_id=98765432109, package_id=3)
    mock_model = PackageTransaction(id=1, transaction_id=98765432109, package_id=3)

    # Simulate what SQLAlchemy would do
    def commit_and_refresh(obj):
        obj.id = 1  # Simulate DB assigning an ID

    mock_session.add.side_effect = lambda x: None
    mock_session.commit.side_effect = lambda: None
    mock_session.refresh.side_effect = commit_and_refresh

    # Act
    result = service.create_transaction_package(dto_input)

    # Assert
    mock_session.add.assert_called()
    mock_session.commit.assert_called()
    mock_session.refresh.assert_called()

    assert isinstance(result, TransactionPackageDTO)
    assert result.id == 1
    assert result.transaction_id == 98765432109
    assert result.package_id == 3


def test_get_all_filters_date_range_by_transaction_date():
    mock_session = MagicMock()
    query = MagicMock()
    query.count.return_value = 0
    query.order_by.return_value = query
    query.all.return_value = []
    mock_session.query.return_value = query

    repo = TransactionRepository(db_session=mock_session)
    repo._date_range_from_filter = MagicMock(return_value=(date(2026, 7, 31), date(2026, 8, 31)))
    repo._apply_date_filter = MagicMock(side_effect=lambda filtered_query, *_: filtered_query)
    repo._apply_datetime_filter = MagicMock(side_effect=AssertionError("transaction_time should not be used"))
    repo.get_list = MagicMock()

    date_filter = DateFilterDTO(
        start_date=datetime(2026, 7, 31, 0, 0, 0),
        last_date=datetime(2026, 8, 31, 23, 59, 59),
        status=TransactionType.All,
    )

    result = repo.get_all(date_filter=date_filter, skip=0, limit=64)

    repo._date_range_from_filter.assert_called_once_with(date_filter)
    repo._apply_date_filter.assert_called_once()
    assert repo._apply_date_filter.call_args.args[1] is Transaction.transaction_date
    assert result == {"data": [], "total": 0}
