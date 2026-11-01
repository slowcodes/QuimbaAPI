import os
from types import SimpleNamespace

os.environ.setdefault("DATABASE_URL", "postgresql://localhost:5432/testdb")

from fastapi import FastAPI
from fastapi.testclient import TestClient

from dtos.auth import UserDTO
from routers.business_router import business_router, get_business_repository
from security.dependencies import get_current_active_user


def test_get_my_businesses_returns_authenticated_users_businesses():
    app = FastAPI()
    app.include_router(business_router)
    app.dependency_overrides[get_current_active_user] = lambda: UserDTO(id=9, username="nd_ekekwe")

    class FakeBusinessRepository:
        def get_user_businesses(self, user_id):
            assert user_id == 9
            return [
                SimpleNamespace(
                    id=1,
                    business_name="Yemahashua Multi Stores",
                    rc_number="8856733",
                    branches=[
                        SimpleNamespace(
                            id=11,
                            branch_type="HeadOffice",
                            address=None,
                            lga_id=None,
                            phone=None,
                            email=None,
                        ),
                        SimpleNamespace(
                            id=12,
                            branch_type="BranchOffice",
                            address=None,
                            lga_id=None,
                            phone=None,
                            email=None,
                        ),
                        SimpleNamespace(
                            id=13,
                            branch_type="BranchOffice",
                            address=None,
                            lga_id=None,
                            phone=None,
                            email=None,
                        ),
                        SimpleNamespace(
                            id=14,
                            branch_type="BranchOffice",
                            address=None,
                            lga_id=None,
                            phone=None,
                            email=None,
                        ),
                    ],
                )
            ]

    app.dependency_overrides[get_business_repository] = lambda: FakeBusinessRepository()

    response = TestClient(app).get("/api/business/me")

    assert response.status_code == 200
    payload = response.json()
    assert payload[0]["business_name"] == "Yemahashua Multi Stores"
    assert len(payload[0]["branches"]) == 4
    assert payload[0]["branches"][0]["branch_type"] == "HeadOffice"
