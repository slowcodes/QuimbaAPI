import os
from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

os.environ.setdefault("DATABASE_URL", "postgresql://localhost:5432/testdb")

from repos.consultation.consultant_repository import ConsultantRepository
from dtos.services import BusinessServiceDTO, PriceCodeDTO
from models.consultation import InHourFrequency, InHours
from models.services.services import ServiceType, StoreVisibility
from sqlalchemy.dialects import postgresql


def test_in_hours_frequency_persists_enum_value():
    enum_type = InHours.__table__.c.frequency.type
    process_value = enum_type.bind_processor(postgresql.dialect())

    assert process_value(InHourFrequency.EveryWeekDay) == "EveryWeekday"


def test_get_schedule_bookings_for_date_filters_by_schedule_and_date():
    mock_session = MagicMock()
    query = MagicMock()
    query.filter.return_value = query
    query.options.return_value = query
    query.order_by.return_value = query
    query.all.return_value = []
    mock_session.query.return_value = query

    repo = ConsultantRepository(mock_session)
    result = repo.get_schedule_bookings_for_date(
        schedule_id=7,
        booking_date=date(2026, 11, 4),
    )

    assert result == []
    filters = query.filter.call_args.args
    assert "consultation_queue.schedule_id = :schedule_id_1" in str(filters[0])
    assert "consultation_queue.consultation_time >= " in str(filters[1])
    assert "consultation_queue.consultation_time < " in str(filters[2])


def test_get_consultants_filters_by_specialist_user_branch():
    mock_session = MagicMock()
    query = MagicMock()
    query.filter.return_value = query
    query.offset.return_value = query
    query.limit.return_value = query
    query.all.return_value = []
    mock_session.query.return_value = query

    repo = ConsultantRepository(mock_session)
    result = repo.get_consultants(branch_id=12)

    query.filter.assert_called_once()
    filter_sql = str(query.filter.call_args.args[0])
    assert "consultant_specialist.user_id IN (SELECT" in filter_sql
    assert "business_user.user_id" in filter_sql
    assert "business_user.business_branch_id = :business_branch_id_1" in filter_sql
    assert result == []


def test_get_consultant_queue_filters_by_specialist_user_branch():
    mock_session = MagicMock()
    query = MagicMock()
    query.join.return_value = query
    query.filter.return_value = query
    query.options.return_value = query
    query.order_by.return_value = query
    query.all.return_value = []
    mock_session.query.return_value = query

    repo = ConsultantRepository(mock_session)
    result = repo.get_consultant_queue(status=None, branch_id=12)

    query.filter.assert_called_once()
    filter_sql = str(query.filter.call_args.args[0])
    assert "consultant_specialist.user_id IN (SELECT" in filter_sql
    assert "business_user.user_id" in filter_sql
    assert "business_user.business_branch_id = :business_branch_id_1" in filter_sql
    assert result == []


def test_get_branch_consulting_hours_expands_weekly_schedule_for_branch():
    person = SimpleNamespace(first_name="Ada", last_name="Lovelace")
    specialism = SimpleNamespace(id=3, department="Mathematics", specialist_title="Mathematician")
    consultant = SimpleNamespace(
        user=SimpleNamespace(person=person),
        specializations=[SimpleNamespace(specialism=specialism)]
    )
    schedule = SimpleNamespace(
        id=1,
        start_time=datetime(2026, 10, 26, 9),
        end_time=datetime(2026, 10, 26, 10),
        specialist_id=42,
        frequency=InHourFrequency.Weekly,
        service_id=13,
        consultant=consultant,
    )
    mock_session = MagicMock()
    schedule_query = MagicMock()
    schedule_query.join.return_value = schedule_query
    schedule_query.filter.return_value = schedule_query
    schedule_query.all.return_value = [schedule]

    def query_for_models(*models):
        if len(models) == 1 and models[0] is InHours:
            return schedule_query
        return MagicMock()

    mock_session.query.side_effect = query_for_models

    repo = ConsultantRepository(mock_session)
    repo.service_repository.get_business_service_by_id = MagicMock(return_value=BusinessServiceDTO(
        service_id=13,
        price_code=5,
        pc=PriceCodeDTO(id=5, service_price=100, discount=10),
        ext_turn_around_time=30,
        visibility=StoreVisibility.Active,
        service_type=ServiceType.Consultation,
    ))
    result = repo.get_branch_consulting_hours(
        branch_id=12,
        start_date=date(2026, 11, 2),
        end_date=date(2026, 11, 8),
    )

    assert result == [{
        "physician_name": "Ada Lovelace",
        "specializations": [{
            "id": 3,
            "department": "Mathematics",
            "specialist_title": "Mathematician"
        }],
        "consulting_times": [{
            "id": 1,
            "start_time": "2026-11-02 09:00:00",
            "end_time": "2026-11-02 10:00:00",
            "business_service": {
                "service_id": 13,
                "price_code": 5,
                "pc": {"id": 5, "service_price": 100.0, "discount": 10.0},
                "ext_turn_around_time": 30.0,
                "visibility": "Active",
                "service_type": "Consultation",
            },
        }]
    }]

    branch_filter = schedule_query.filter.call_args.args[0]
    assert "business_user.business_branch_id = :business_branch_id_1" in str(branch_filter)
