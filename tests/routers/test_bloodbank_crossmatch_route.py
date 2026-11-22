from datetime import datetime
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
    BloodUnit,
    ComponentType,
    Crossmatch,
    RhFactor,
    UnitStatus,
)
from models.client import Person
from routers.bloodbank_router import bloodbank_router
from security.dependencies import get_current_active_user


def test_crossmatch_routes_use_authenticated_performer():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Person.__table__.create(engine)
    User.__table__.create(engine)
    ComponentType.__table__.create(engine)
    BloodUnit.__table__.create(engine)
    Crossmatch.__table__.create(engine)

    app = FastAPI()
    app.include_router(bloodbank_router)
    with Session(engine) as session:
        session.add(User(id=73, username="crossmatch-operator"))
        component = ComponentType(
            component_type_id=5,
            product_package=1,
            code="RBC",
            name="Red Blood Cells",
            shelf_life_days=42,
            storage_temp_min_c=2,
            storage_temp_max_c=6,
            default_volume_ml=300,
        )
        unit = BloodUnit(
            id=12,
            blood_group=BloodGroup.O,
            rh_factor=RhFactor.POS,
            volume_ml=450,
            status=UnitStatus.AVAILABLE,
            collected_at=datetime(2026, 11, 17, 9),
            expires_at=datetime(2026, 12, 17, 9),
            bank_id=1,
            component_type_id=5,
            product_package=1,
        )
        other_unit = BloodUnit(
            id=13,
            blood_group=BloodGroup.A,
            rh_factor=RhFactor.NEG,
            volume_ml=450,
            status=UnitStatus.AVAILABLE,
            collected_at=datetime(2026, 11, 17, 10),
            expires_at=datetime(2026, 12, 17, 10),
            bank_id=1,
            component_type_id=5,
            product_package=1,
        )
        session.add_all([component, unit, other_unit])
        session.commit()
        app.dependency_overrides[get_db] = lambda: session
        app.dependency_overrides[get_current_active_user] = lambda: SimpleNamespace(
            id=73
        )
        client = TestClient(app)
        response = client.post(
            "/api/blood-bank/crossmatches",
            json={
                "performed_at": datetime(2026, 11, 18, 1).isoformat(),
                "method": "Serologic",
                "is_compatible": True,
                "unit_id": 12,
            },
        )

        assert response.status_code == 201, response.text
        crossmatch_id = response.json()["id"]
        assert response.json()["unit_id"] == 12
        assert response.json()["is_compatible"] is True
        assert response.json()["performed_by"] == 73
        assert "blood_unit" not in response.json()
        assert "performed_by_user" not in response.json()

        other_response = client.post(
            "/api/blood-bank/crossmatches",
            json={
                "performed_at": datetime(2026, 11, 18, 2).isoformat(),
                "method": "Serologic",
                "is_compatible": False,
                "unit_id": 13,
            },
        )
        assert other_response.status_code == 201, other_response.text

        list_response = client.get("/api/blood-bank/crossmatches?skip=0&limit=100")
        assert list_response.status_code == 200
        assert len(list_response.json()) == 2
        assert list_response.json()[0]["performed_by"] == 73
        assert "blood_unit" not in list_response.json()[0]

        filtered_response = client.get(
            "/api/blood-bank/crossmatches?skip=0&limit=100&unit=12"
        )
        assert filtered_response.status_code == 200
        assert len(filtered_response.json()) == 1
        assert filtered_response.json()[0]["unit_id"] == 12
        assert "blood_unit" not in filtered_response.json()[0]

        get_response = client.get(f"/api/blood-bank/crossmatches/{crossmatch_id}")
        assert get_response.status_code == 200
        assert get_response.json()["is_compatible"] is True

    engine.dispose()
