from datetime import datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from db import get_db
from models.bloodbank import Bank, TemperatureLog
from routers.bloodbank_router import bloodbank_router
from security.dependencies import get_current_active_user


def create_client(session):
    app = FastAPI()
    app.include_router(bloodbank_router)
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_active_user] = lambda: {"id": 1}
    return TestClient(app)


def test_get_temperature_logs_for_specific_bank():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Bank.__table__.create(engine)
    TemperatureLog.__table__.create(engine)

    with Session(engine) as session:
        bank = Bank(
            name="Test Bank",
            min_temp_c=2,
            max_temp_c=6,
            capacity_units=100,
        )
        other_bank = Bank(
            name="Other Test Bank",
            min_temp_c=2,
            max_temp_c=6,
            capacity_units=100,
        )
        session.add_all([bank, other_bank])
        session.flush()
        session.add_all(
            [
                TemperatureLog(
                    location_id=bank.id,
                    recorded_at=datetime(2026, 11, 14, 12),
                    temperature_c=4,
                    is_excursion=False,
                    recorded_by=1,
                ),
                TemperatureLog(
                    location_id=other_bank.id,
                    recorded_at=datetime(2026, 11, 14, 12),
                    temperature_c=9,
                    is_excursion=True,
                    recorded_by=1,
                ),
            ]
        )
        session.commit()

        response = create_client(session).get(
            f"/api/blood-bank/banks/{bank.id}/temperature-logs"
        )

        assert response.status_code == 200
        assert len(response.json()) == 1
        assert response.json()[0]["location_id"] == bank.id
        assert response.json()[0]["temperature_c"] == "4.0"
        assert response.json()[0]["is_excursion"] is False

    engine.dispose()


def test_get_temperature_logs_returns_404_for_missing_bank():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Bank.__table__.create(engine)
    TemperatureLog.__table__.create(engine)

    with Session(engine) as session:
        response = create_client(session).get(
            "/api/blood-bank/banks/999/temperature-logs"
        )

    assert response.status_code == 404
    engine.dispose()
