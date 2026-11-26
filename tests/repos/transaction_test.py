import os
from unittest.mock import MagicMock
from datetime import date, datetime

os.environ.setdefault("DATABASE_URL", "postgresql://user:pass@localhost:5432/testdb")

from dtos.lab import DateFilterDTO
from dtos.services import ServiceBookingDTO
from dtos.transaction import TransactionDTO, TransactionPackageDTO
from models.transaction import PackageTransaction, Transaction, TransactionType
from repos.transaction_repository import TransactionRepository
from models.services.services import BookingType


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
    query.filter.return_value = query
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

    result = repo.get_all(date_filter=date_filter, skip=0, limit=64, branch_id=12)

    repo._date_range_from_filter.assert_called_once_with(date_filter)
    repo._apply_date_filter.assert_called_once()
    assert repo._apply_date_filter.call_args.args[1] is Transaction.transaction_date
    assert any(
        str(call.args[0]) == "transaction.business_branch_id = :business_branch_id_1"
        for call in query.filter.call_args_list
    )
    assert result == {"data": [], "total": 0}


def test_get_all_lab_filters_by_laboratory_branch_id():
    mock_session = MagicMock()
    query = MagicMock()
    query.join.return_value = query
    query.filter.return_value = query
    query.options.return_value = query
    query.count.return_value = 0
    query.order_by.return_value = query
    query.all.return_value = []
    mock_session.query.return_value = query

    repo = TransactionRepository(db_session=mock_session)
    repo.get_list = MagicMock()

    result = repo.get_all_lab(laboratory_branch_id=12)

    filters = " ".join(str(call.args[0]) for call in query.filter.call_args_list)
    assert "laboratory.branch_id = :branch_id_1" in filters
    assert result == {"data": [], "total": 0}


def test_get_all_bloodbank_filters_to_bloodbank_product_sales():
    mock_session = MagicMock()
    query = MagicMock()
    transaction = Transaction(id=12)
    query.filter.return_value = query
    query.count.return_value = 1
    query.order_by.return_value = query
    query.limit.return_value = query
    query.all.return_value = [transaction]
    mock_session.query.return_value = query

    repo = TransactionRepository(db_session=mock_session)
    repo.get_list = MagicMock(return_value={"id": transaction.id})

    result = repo.get_all_bloodbank(branch_id=4)

    bloodbank_sales_filter = query.filter.call_args_list[0].args[0]
    assert "blood_bank_component_types" in str(bloodbank_sales_filter)
    assert result == {"data": [{"id": transaction.id}], "total": 1}
    repo.get_list.assert_called_once_with(transaction, BookingType.Aggregate)


def test_sales_are_nested_under_sales_services():
    service_booking = ServiceBookingDTO(
        id=3,
        client_id=5,
        transaction_id=12,
        sales=[{"id": 8, "product_id": 7, "quantity": 2}],
    )

    assert service_booking.sales[0].id == 8
    assert "sales" not in TransactionDTO.model_fields


def test_create_transaction_assigns_branch(monkeypatch):
    mock_session = MagicMock()
    repo = TransactionRepository(db_session=mock_session)
    monkeypatch.setattr("repos.transaction_repository.generate_transaction_id", lambda: 123)
    repo.tid_exist = lambda _: True

    def add_transaction(transaction):
        transaction.transaction_date = date(2026, 8, 1)
        transaction.transaction_time = datetime(2026, 8, 1, 12, 0, 0)

    mock_session.add.side_effect = add_transaction

    result = repo.create_transaction(discount=0, user_id=5, branch_id=12)

    assert result["business_branch_id"] == 12
    assert mock_session.add.call_args.args[0].business_branch_id == 12
