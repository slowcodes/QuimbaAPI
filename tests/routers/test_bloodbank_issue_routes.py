from datetime import datetime
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from db import get_db
from models.auth import User
from models.bloodbank import Issue, IssueItem
from models.client import Person
from routers.bloodbank_router import bloodbank_router
from security.dependencies import get_current_active_user


def test_issue_routes_use_authenticated_issuer_and_support_free_text_recipient():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Person.__table__.create(engine)
    User.__table__.create(engine)
    Issue.__table__.create(engine)
    IssueItem.__table__.create(engine)

    app = FastAPI()
    app.include_router(bloodbank_router)
    with Session(engine) as session:
        session.add(User(id=73, username="blood-bank-operator"))
        session.commit()
        app.dependency_overrides[get_db] = lambda: session
        app.dependency_overrides[get_current_active_user] = lambda: SimpleNamespace(
            id=73
        )
        client = TestClient(app)
        response = client.post(
            "/api/blood-bank/issues",
            json={
                "issued_at": datetime(2026, 11, 19, 9).isoformat(),
                "received_by": "Jane Recipient",
                "items": [{"unit_id": 321}],
                "issued_by": 99,
            },
        )

        assert response.status_code == 422

        response = client.post(
            "/api/blood-bank/issues",
            json={
                "issued_at": datetime(2026, 11, 19, 9).isoformat(),
                "received_by": "Jane Recipient",
                "items": [{"unit_id": 321}],
            },
        )
        assert response.status_code == 201, response.text
        issue_id = response.json()["issue_id"]
        assert response.json()["received_by"] == "Jane Recipient"
        assert response.json()["issued_by"] == 73
        assert response.json()["user_issued_by"]["id"] == 73
        assert response.json()["user_issued_by"]["username"] == "blood-bank-operator"
        assert len(response.json()["items"]) == 1
        assert response.json()["items"][0]["unit_id"] == 321
        assert "sales_service_id" not in response.json()

        issue_response = client.get(f"/api/blood-bank/issues/{issue_id}")
        assert issue_response.status_code == 200
        assert issue_response.json()["received_by"] == "Jane Recipient"
        assert issue_response.json()["user_issued_by"]["id"] == 73
        assert issue_response.json()["items"][0]["unit_id"] == 321

        missing_items_response = client.post(
            "/api/blood-bank/issues",
            json={
                "issued_at": datetime(2026, 11, 19, 10).isoformat(),
                "received_by": "Jane Recipient",
            },
        )
        assert missing_items_response.status_code == 422

    engine.dispose()
