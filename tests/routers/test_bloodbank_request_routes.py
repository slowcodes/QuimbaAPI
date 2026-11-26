from datetime import date, datetime
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from db import get_db
from models.auth import User
from models.bloodbank import (
    BloodGroup,
    BloodRequest,
    BloodRequestItem,
    BloodUnit,
    ComponentType,
    Crossmatch,
    DonationStatus,
    RhFactor,
    UnitStatus,
    UrgencyLevel,
)
from models.client import (
    Client,
    Lga,
    MaritalStatus,
    Occupation,
    OrganizationPeople,
    Person,
    Privacy,
    Sex,
    State,
)
from models.product import Product
from routers.bloodbank_router import bloodbank_router
from security.dependencies import get_current_active_user


def test_list_blood_requests_includes_client_requester_and_crossmatches():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    for model in (
        Person,
        State,
        Lga,
        Occupation,
        Client,
        Privacy,
        OrganizationPeople,
        User,
    ):
        model.__table__.create(engine)
    Product.__table__.create(engine)
    for model in (ComponentType, BloodUnit, BloodRequest, BloodRequestItem, Crossmatch):
        model.__table__.create(engine)

    app = FastAPI()
    app.include_router(bloodbank_router)
    with Session(engine) as session:
        person = Person(
            id=3,
            first_name="Request",
            last_name="Client",
            sex=Sex.Female,
            phone="12345678901",
        )
        client = Client(
            id=5,
            person_id=3,
            marital_status=MaritalStatus.Single,
            date_of_birth=date(1990, 1, 1),
            address="Main street",
            person=person,
        )
        requester = User(id=7, username="requester", password="do-not-return")
        component = ComponentType(
            component_type_id=4,
            code="RBC",
            name="Red Blood Cells",
            shelf_life_days=42,
            storage_temp_min_c=2,
            storage_temp_max_c=6,
            default_volume_ml=300,
        )
        request = BloodRequest(
            id=11,
            client_id=5,
            blood_group=BloodGroup.O,
            rh_factor=RhFactor.POS,
            requested_by=7,
            urgency_level=UrgencyLevel.URGENT,
            status=DonationStatus.STARTED,
            requested_at=datetime(2026, 11, 18, 8),
            needed_by=datetime(2026, 11, 19, 8),
            client=client,
            requested_by_user=requester,
        )
        request_item = BloodRequestItem(
            item_id=23,
            request_id=11,
            component_type_id=4,
            abo_group=BloodGroup.O,
            rh_factor=RhFactor.POS,
            quantity=2,
            require_irradiated=False,
            require_leukoreduced=True,
            require_cmv_negative=False,
        )
        unit = BloodUnit(
            id=13,
            blood_group=BloodGroup.O,
            rh_factor=RhFactor.POS,
            volume_ml=450,
            status=UnitStatus.AVAILABLE,
            collected_at=datetime(2026, 11, 17, 8),
            expires_at=datetime(2026, 12, 17, 8),
            component_type_id=4,
        )
        crossmatch = Crossmatch(
            id=17,
            request_id=11,
            recipient_id=5,
            unit_id=13,
            performed_at=datetime(2026, 11, 18, 9),
            method="Serologic",
            is_compatible=True,
            performed_by=7,
            request=request,
            blood_unit=unit,
            performed_by_user=requester,
        )
        session.add_all([component, request, request_item, crossmatch])
        session.commit()

        app.dependency_overrides[get_db] = lambda: session
        app.dependency_overrides[get_current_active_user] = lambda: SimpleNamespace(
            id=7
        )
        response = TestClient(app).get("/api/blood-bank/requests?skip=0&limit=100")

        assert response.status_code == 200
        request_data = response.json()[0]
        assert request_data["client"]["id"] == 5
        assert request_data["client"]["person"]["first_name"] == "Request"
        assert request_data["requested_by_user"]["id"] == 7
        assert "password" not in request_data["requested_by_user"]
        assert request_data["items"][0]["component_type"] == {
            "component_type_id": 4,
            "code": "RBC",
            "name": "Red Blood Cells",
            "shelf_life_days": 42,
            "storage_temp_min_c": 2,
            "storage_temp_max_c": 6,
            "default_volume_ml": 300,
            "product_id": None,
            "product": None,
        }
        assert request_data["crossmatches"][0]["id"] == 17
        assert request_data["crossmatches"][0]["is_compatible"] is True
        assert request_data["crossmatches"][0]["blood_unit"]["id"] == 13
        assert request_data["crossmatches"][0]["blood_unit"]["component"] == {
            "component_type_id": 4,
            "code": "RBC",
            "name": "Red Blood Cells",
            "shelf_life_days": 42,
            "storage_temp_min_c": 2,
            "storage_temp_max_c": 6,
            "default_volume_ml": 300,
            "product_id": None,
            "product": None,
        }

    engine.dispose()
