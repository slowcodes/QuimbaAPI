from datetime import datetime
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from db import get_db
from models.auth import User
from models.client import Client, Lga, Occupation, Person, Privacy, State
from models.bloodbank import (
    Appointment,
    BloodGroup,
    ComponentType,
    BloodUnit,
    DonorScreening,
    DonationStatus,
    Donations,
    Donors,
    RhFactor,
    UnitStatus,
)
from models.services.services import ServiceBooking
from models.product import Product
from models.product import ProductPackage
from routers.bloodbank_router import bloodbank_router
from security.dependencies import get_current_active_user


def create_client(session):
    app = FastAPI()
    app.include_router(bloodbank_router)
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_active_user] = lambda: SimpleNamespace(id=73)
    return TestClient(app)


def test_screening_is_created_with_appointment_and_booking_not_donation():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Person.__table__.create(engine)
    State.__table__.create(engine)
    Lga.__table__.create(engine)
    Occupation.__table__.create(engine)
    Client.__table__.create(engine)
    Privacy.__table__.create(engine)
    User.__table__.create(engine)
    Donors.__table__.create(engine)
    Donations.__table__.create(engine)
    Appointment.__table__.create(engine)
    DonorScreening.__table__.create(engine)
    ServiceBooking.__table__.create(engine)

    with Session(engine) as session:
        client = create_client(session)
        session.add(
            Donors(
                id=1,
                blood_group=BloodGroup.O,
                rh_factor=RhFactor.POS,
                status=DonationStatus.STARTED,
            )
        )
        session.add(
            ServiceBooking(
                id=42,
                client_id=1,
                transaction_id=9001,
            )
        )
        session.add(User(id=73, username="blood-collector"))
        session.commit()

        appointment_response = client.post(
            "/api/blood-bank/appointments",
            json={
                "donor_id": 1,
                "branch_id": 1,
                "scheduled_at": "2026-11-15T08:30:00",
                "donation_type": "WHOLE_BLOOD",
                "status": DonationStatus.STARTED.value,
            },
        )
        assert appointment_response.status_code == 201
        appointment_id = appointment_response.json()["appointment_id"]

        donation_response = client.post(
            "/api/blood-bank/donations",
            json={
                "appointment_id": appointment_id,
                "donation_type": "WHOLE_BLOOD",
                "status": "STARTED",
                "collected_at": "2026-11-15T09:00:00",
                "volume_ml": 450,
                "bag_lot_number": "LOT-2026-001",
            },
        )
        assert donation_response.status_code == 201
        donation_id = donation_response.json()["id"]
        assert donation_response.json()["appointment_id"] == appointment_id
        assert donation_response.json()["collected_by"] == 73
        assert donation_response.json()["collector"]["id"] == 73
        assert donation_response.json()["collector"]["username"] == "blood-collector"
        assert donation_response.json()["bag_lot_number"] == "LOT-2026-001"
        assert "donor_id" not in donation_response.json()
        assert "test_booking_id" not in donation_response.json()

        screening_response = client.post(
            "/api/blood-bank/donor-screenings",
            json={
                "donor_id": 1,
                "appointment_id": appointment_id,
                "screening_date": "2026-11-15T08:30:00",
                "screened_at": "2026-11-15T08:45:00",
                "is_eligible": True,
                "vitals_checked": True,
                "test_booking_id": 42,
            },
        )
        assert screening_response.status_code == 201
        screening_id = screening_response.json()["id"]
        assert screening_response.json()["test_booking_id"] == 42
        assert screening_response.json()["screened_by"] == 73

        screening_read_response = client.get(
            f"/api/blood-bank/donor-screenings/{screening_id}"
        )
        donation_read_response = client.get(
            f"/api/blood-bank/donations/{donation_id}"
        )
        assert screening_read_response.status_code == 200
        assert screening_read_response.json()["test_booking_id"] == 42
        assert screening_read_response.json()["appointment_id"] == appointment_id
        assert donation_read_response.status_code == 200
        assert "test_booking_id" not in donation_read_response.json()
        assert donation_read_response.json()["collector"]["id"] == 73
        assert donation_read_response.json()["collector"]["username"] == "blood-collector"

        screenings_response = client.get(
            "/api/blood-bank/donor-screenings?skip=0&limit=100"
        )
        assert screenings_response.status_code == 200
        screening_data = screenings_response.json()[0]
        assert screening_data["donor"]["id"] == 1
        assert screening_data["appointment"]["appointment_id"] == appointment_id
        assert screening_data["appointment"]["scheduled_at"] == "2026-11-15T08:30:00"
        assert screening_data["test_booking"]["id"] == 42
        assert screening_data["test_booking"]["transaction_id"] == 9001

        invalid_donation_response = client.post(
            "/api/blood-bank/donations",
            json={
                "appointment_id": appointment_id,
                "donation_type": "WHOLE_BLOOD",
                "status": "STARTED",
                "collected_at": "2026-11-15T09:00:00",
                "volume_ml": 450,
                "bag_lot_number": "LOT-2026-002",
                "test_booking_id": 42,
            },
        )
        assert invalid_donation_response.status_code == 422

    engine.dispose()


def test_list_units_filters_by_bank_id():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Product.__table__.create(engine)
    ProductPackage.__table__.create(engine)
    ComponentType.__table__.create(engine)
    BloodUnit.__table__.create(engine)

    with Session(engine) as session:
        session.add_all(
            [
                BloodUnit(
                    blood_group=BloodGroup.O,
                    rh_factor=RhFactor.POS,
                    volume_ml=450,
                    status=UnitStatus.AVAILABLE,
                    collected_at=datetime(2026, 11, 15, 9),
                    expires_at=datetime(2026, 12, 15, 9),
                    bank_id=1,
                ),
                BloodUnit(
                    blood_group=BloodGroup.A,
                    rh_factor=RhFactor.NEG,
                    volume_ml=450,
                    status=UnitStatus.AVAILABLE,
                    collected_at=datetime(2026, 11, 15, 9),
                    expires_at=datetime(2026, 12, 15, 9),
                    bank_id=2,
                ),
            ]
        )
        session.commit()

        response = create_client(session).get(
            "/api/blood-bank/units?bank_id=1&skip=0&limit=100"
        )

        assert response.status_code == 200
        assert len(response.json()) == 1
        assert response.json()[0]["bank_id"] == 1

    engine.dispose()


def test_create_component_type_with_product_details():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Product.__table__.create(engine)
    ProductPackage.__table__.create(engine)
    ComponentType.__table__.create(engine)

    with Session(engine) as session:
        response = create_client(session).post(
            "/api/blood-bank/component-types",
            json={
                "code": "WHOLE",
                "name": "Whole blood",
                "shelf_life_days": 35,
                "storage_temp_min_c": 2,
                "storage_temp_max_c": 6,
                "default_volume_ml": 450,
                "product": {"product_name": "Whole blood"},
            },
        )

        assert response.status_code == 201
        assert response.json()["product_id"] is not None
        assert response.json()["product"]["product_name"] == "Whole blood"

    engine.dispose()
