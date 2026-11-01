import os
from datetime import date
from unittest.mock import MagicMock

import pytest

os.environ.setdefault("DATABASE_URL", "postgresql://user:pass@localhost:5432/testdb")

from dtos.services import BusinessServiceDTO, PriceCodeDTO, ServiceBookingDetailDTO
from models.lab.lab import LabServicesQueue, QueueStatus
from models.services.services import (
    BookingStatus,
    BusinessServices,
    PriceCode,
    ServiceBooking,
    ServiceBookingDetail,
)
from models.transaction import Transaction, TransactionType
from repos.payment_repository import PaymentRepository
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
        branch_id=12,
        client_id=0,
        lab_id=0,
        start_date="2026-07-31",
        last_date="2026-08-30",
    )

    assert repo._parse_date_filter_value("2026-07-31") == date(2026, 7, 31)
    assert repo._parse_date_filter_value("2026-08-30") == date(2026, 8, 30)
    assert query.filter.call_args_list[0].args[0].left.compare(
        Transaction.__table__.c.business_branch_id
    )
    assert query.filter.call_args_list[1].args[0].left.compare(
        Transaction.__table__.c.transaction_date
    )
    assert result == {"data": [], "total": 0}


def test_transaction_date_default_is_evaluated_per_insert():
    default_arg = Transaction.__table__.c.transaction_date.default.arg

    assert callable(default_arg)
    assert not isinstance(default_arg, date)
    assert default_arg(None) == date.today()


def test_create_service_booking_detail_creates_and_uses_price_code_for_new_service(monkeypatch):
    class SessionStub:
        def __init__(self):
            self.added = []

        def add(self, entity):
            self.added.append(entity)

        def flush(self):
            for entity in self.added:
                if isinstance(entity, PriceCode) and entity.id is None:
                    entity.id = 101
                elif isinstance(entity, BusinessServices) and entity.service_id is None:
                    entity.service_id = 202

        def commit(self):
            pass

        def refresh(self, entity):
            pass

    session = SessionStub()
    monkeypatch.setattr(
        ServiceRepository,
        "_update_booking_and_transaction_status",
        lambda _self, _booking_id: None,
    )
    repo = ServiceRepository(session)
    booking_detail = ServiceBookingDetailDTO(
        service_id=0,
        price_code=0,
        booking_id=303,
        business_service=BusinessServiceDTO(
            service_id=0,
            ext_turn_around_time=0,
            visibility="Active",
            service_type="Enrollment",
            pc=PriceCodeDTO(service_price=25, discount=5),
        ),
    )

    repo.create_service_booking_detail(booking_detail)

    created_price_code = next(entity for entity in session.added if isinstance(entity, PriceCode))
    created_business_service = next(entity for entity in session.added if isinstance(entity, BusinessServices))
    created_booking_detail = next(entity for entity in session.added if isinstance(entity, ServiceBookingDetail))
    assert created_price_code.service_price == 25
    assert created_price_code.discount == 5
    assert created_business_service.price_code == created_price_code.id == 101
    assert created_booking_detail.price_code == created_price_code.id
    assert created_booking_detail.service_id == created_business_service.service_id == 202


@pytest.mark.parametrize(
    ("queue_statuses", "expected_booking_status"),
    [
        ([], BookingStatus.Processed),
        ([QueueStatus.Processed], BookingStatus.Processed),
        ([QueueStatus.Processed, QueueStatus.Processing], BookingStatus.Processing),
        ([QueueStatus.Processing], BookingStatus.Processing),
    ],
)
def test_booking_is_processed_only_when_all_lab_queues_are_processed(
    monkeypatch, queue_statuses, expected_booking_status
):
    class QueryStub:
        def __init__(self, result):
            self.result = result

        def filter(self, *_args):
            return self

        def join(self, *_args):
            return self

        def first(self):
            return self.result

        def all(self):
            return self.result

    booking = ServiceBooking(id=303, transaction_id=404, booking_status=BookingStatus.Processing)
    transaction = Transaction(id=404)
    queues = [LabServicesQueue(status=status) for status in queue_statuses]
    session = MagicMock()
    session.query.side_effect = lambda model: QueryStub(
        booking if model is ServiceBooking else queues if model is LabServicesQueue else transaction
    )
    monkeypatch.setattr(
        PaymentRepository,
        "computeTransactionTotal",
        lambda _self, _transaction_id: {"balance": 0},
    )

    ServiceRepository(session)._update_booking_and_transaction_status(booking.id)

    assert booking.booking_status == expected_booking_status
    assert transaction.transaction_status == TransactionType.Closed


def test_transaction_remains_open_when_balance_is_positive(monkeypatch):
    class QueryStub:
        def __init__(self, result):
            self.result = result

        def filter(self, *_args):
            return self

        def join(self, *_args):
            return self

        def first(self):
            return self.result

        def all(self):
            return self.result

    booking = ServiceBooking(id=303, transaction_id=404)
    transaction = Transaction(id=404, transaction_status=TransactionType.Open)
    session = MagicMock()
    session.query.side_effect = lambda model: QueryStub(
        booking if model is ServiceBooking else [] if model is LabServicesQueue else transaction
    )
    monkeypatch.setattr(
        PaymentRepository,
        "computeTransactionTotal",
        lambda _self, _transaction_id: {"balance": 10},
    )

    ServiceRepository(session)._update_booking_and_transaction_status(booking.id)

    assert transaction.transaction_status == TransactionType.Open
