from calendar import monthrange
from datetime import date, datetime, time, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from db import get_db
from models.auth import BusinessUser, User
from models.bloodbank import (
    Appointment,
    Bank,
    BloodGroup,
    BloodRequest,
    BloodRequestItem,
    BloodUnit,
    ComponentType,
    DonationStatus,
    DonationType,
    Donations,
    Donors,
    RhFactor,
    UnitStatus,
    UrgencyLevel,
)
from models.business import BusinessBranch
from models.client import (
    BusinessClient,
    Client,
    MaritalStatus,
    Organization,
    OrganizationPeople,
    Person,
    Sex,
)
from routers.bloodbank_dashboard_router import bloodbank_dashboard_router
from security.dependencies import get_current_active_user


def create_dashboard_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    models = (
        Person,
        User,
        BusinessBranch,
        BusinessUser,
        Bank,
        ComponentType,
        Client,
        BusinessClient,
        Donors,
        Organization,
        OrganizationPeople,
        Appointment,
        BloodRequest,
        BloodRequestItem,
        Donations,
        BloodUnit,
    )
    for model in models:
        model.__table__.create(engine, checkfirst=True)

    session = Session(engine)
    session.add_all(
        [
            User(id=73, username="dashboard-user"),
            BusinessBranch(id=11, business_id=1),
            BusinessBranch(id=12, business_id=1),
            BusinessUser(user_id=73, business_branch_id=11),
            Bank(
                id=21,
                name="Permitted Bank",
                business_branch_id=11,
                min_temp_c=2,
                max_temp_c=6,
                capacity_units=1000,
            ),
            Bank(
                id=22,
                name="Other Bank",
                business_branch_id=12,
                min_temp_c=2,
                max_temp_c=6,
                capacity_units=1000,
            ),
        ]
    )
    session.commit()

    app = FastAPI()
    app.include_router(bloodbank_dashboard_router)
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_active_user] = lambda: SimpleNamespace(
        id=73
    )
    return engine, session, TestClient(app)


def add_unit(
    session,
    unit_id,
    *,
    status=UnitStatus.AVAILABLE,
    expires_at=None,
    collected_at=None,
    bank_id=21,
    is_deleted=False,
):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    session.add(
        BloodUnit(
            id=unit_id,
            blood_group=BloodGroup.O,
            rh_factor=RhFactor.POS,
            volume_ml=450,
            status=status,
            collected_at=collected_at or now,
            expires_at=expires_at or now + timedelta(days=30),
            bank_id=bank_id,
            is_deleted=is_deleted,
        )
    )
    session.commit()


def add_client_and_donor(session, client_id, donor_id, name, enrollment_date):
    person = Person(
        id=client_id,
        first_name=name,
        last_name="Donor",
        sex=Sex.Female,
        enrollment_date=enrollment_date,
    )
    client = Client(
        id=client_id,
        person=person,
        marital_status=MaritalStatus.Single,
        date_of_birth=date(1990, 1, 1),
    )
    donor = Donors(
        id=donor_id,
        client=client,
        blood_group=BloodGroup.O,
        rh_factor=RhFactor.POS,
        status=DonationStatus.COMPLETED,
    )
    session.add_all(
        [
            person,
            client,
            donor,
            BusinessClient(client_id=client_id, business_branch_id=11),
        ]
    )
    session.flush()
    return donor


def test_dashboard_supports_each_period_and_populates_every_chart_day():
    engine, session, client = create_dashboard_client()
    try:
        today = datetime.now(timezone.utc).date()
        for period, day_count in (
            ("today", 1),
            ("week", 7),
            ("month", monthrange(today.year, today.month)[1]),
        ):
            response = client.get(
                f"/api/bloodbank/dashboard?period={period}&bank_id=21"
            )
            assert response.status_code == 200, response.text
            data = response.json()
            assert data["period"] == period
            assert len(data["donation_activity"]["daily"]) == day_count
            assert data["period_start"].endswith("Z")
            assert data["period_end"].endswith("Z")
            assert all(day["units"] == 0 for day in data["donation_activity"]["daily"])

        timezone_response = client.get(
            "/api/bloodbank/dashboard?period=today&bank_id=21&timezone=America/Los_Angeles"
        )
        assert timezone_response.status_code == 200
        timezone_data = timezone_response.json()
        start = datetime.fromisoformat(
            timezone_data["period_start"].replace("Z", "+00:00")
        ).astimezone(ZoneInfo("America/Los_Angeles"))
        end = datetime.fromisoformat(
            timezone_data["period_end"].replace("Z", "+00:00")
        ).astimezone(ZoneInfo("America/Los_Angeles"))
        assert start.hour == end.hour == 0
        assert end.date() == start.date() + timedelta(days=1)
    finally:
        session.close()
        engine.dispose()


def test_inventory_counts_current_stock_and_expiring_units():
    engine, session, client = create_dashboard_client()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    try:
        add_unit(session, 1, status=UnitStatus.AVAILABLE)
        add_unit(session, 2, status=UnitStatus.AVAILABLE)
        add_unit(session, 3, status=UnitStatus.RESERVED)
        add_unit(session, 4, status=UnitStatus.QUARANTINE)
        add_unit(
            session,
            5,
            status=UnitStatus.AVAILABLE,
            expires_at=now + timedelta(days=2),
        )
        add_unit(
            session,
            6,
            status=UnitStatus.DISCARDED,
            expires_at=now + timedelta(days=2),
        )
        add_unit(
            session,
            9,
            status=UnitStatus.QUARANTINE,
            expires_at=now + timedelta(days=3),
        )
        add_unit(
            session,
            7,
            status=UnitStatus.AVAILABLE,
            expires_at=now - timedelta(seconds=1),
        )
        add_unit(session, 8, is_deleted=True)

        data = client.get("/api/bloodbank/dashboard?bank_id=21").json()
        assert data["inventory"]["total_units"] == 6
        assert data["inventory"]["available_units"] == 3
        assert data["inventory"]["reserved_units"] == 1
        assert data["inventory"]["available_percent"] == 50.0
        assert data["inventory"]["reserved_percent"] == 16.7
        assert data["metrics"]["expiring_units"] == 2
        assert [item["unit"]["id"] for item in data["expiring_units"]] == [5, 9]
    finally:
        session.close()
        engine.dispose()


def test_request_queue_orders_urgency_then_oldest_and_counts_active_requests():
    engine, session, client = create_dashboard_client()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    try:
        component = ComponentType(
            component_type_id=1,
            code="RBC",
            name="Packed red cells",
            shelf_life_days=42,
            storage_temp_min_c=2,
            storage_temp_max_c=6,
            default_volume_ml=450,
        )
        session.add(component)
        requests = []
        for request_id, urgency, requested_at, status in (
            (1, UrgencyLevel.URGENT, now - timedelta(hours=2), DonationStatus.STARTED),
            (2, UrgencyLevel.EMERGENCY, now - timedelta(hours=1), DonationStatus.STARTED),
            (3, UrgencyLevel.URGENT, now - timedelta(hours=3), DonationStatus.STARTED),
            (4, UrgencyLevel.EMERGENCY, now, DonationStatus.COMPLETED),
        ):
            client_id = 100 + request_id
            person = Person(
                id=client_id,
                first_name="Facility",
                last_name=str(request_id),
                sex=Sex.Female,
            )
            blood_client = Client(
                id=client_id,
                person=person,
                marital_status=MaritalStatus.Single,
                date_of_birth=date(1980, 1, 1),
            )
            request = BloodRequest(
                id=request_id,
                client=blood_client,
                blood_group=BloodGroup.O,
                rh_factor=RhFactor.NEG,
                urgency_level=urgency,
                status=status,
                requested_at=requested_at,
                needed_by=now + timedelta(hours=5),
            )
            session.add_all(
                [
                    person,
                    blood_client,
                    BusinessClient(
                        client_id=client_id,
                        business_branch_id=11,
                    ),
                    request,
                ]
            )
            if request_id != 4:
                requests.append(request_id)
        session.flush()
        session.add_all(
            [
                BloodRequestItem(
                    request_id=request_id,
                    component_type_id=1,
                    abo_group=BloodGroup.O,
                    rh_factor=RhFactor.NEG,
                    quantity=request_id,
                    require_irradiated=False,
                    require_leukoreduced=False,
                    require_cmv_negative=False,
                )
                for request_id in requests
            ]
        )
        session.commit()

        response = client.get("/api/bloodbank/dashboard?bank_id=21")
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["metrics"]["pending_requests"] == 3
        assert data["metrics"]["urgent_requests"] == 3
        assert [item["request"]["id"] for item in data["request_queue"]] == [2, 3, 1]
        assert data["request_queue"][0]["component"] == "Packed red cells"
        assert data["request_queue"][0]["units"] == 2
    finally:
        session.close()
        engine.dispose()


def test_donation_aggregation_recent_donations_and_period_comparisons():
    engine, session, client = create_dashboard_client()
    try:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        local_today = now.date()
        donor = add_client_and_donor(
            session, 301, 401, "Jordan", now - timedelta(days=1)
        )
        add_client_and_donor(
            session, 302, 402, "Current", now
        )
        add_client_and_donor(
            session, 303, 403, "Current2", now
        )
        appointment = Appointment(
            appointment_id=501,
            donor=donor,
            branch_id=11,
            scheduled_at=now,
            donation_type=DonationType.WHOLE_BLOOD,
            status=DonationStatus.STARTED,
            created_at=now,
        )
        session.add(appointment)
        session.flush()

        current_start = datetime.combine(local_today, time.min)
        previous_start = current_start - timedelta(days=1)
        for unit_id, collected_at in (
            (701, current_start + timedelta(hours=1)),
            (702, current_start + timedelta(hours=2)),
            (703, current_start + timedelta(hours=3)),
            (704, previous_start + timedelta(hours=1)),
        ):
            add_unit(session, unit_id, collected_at=collected_at)
        session.add_all(
            [
                Donations(
                    id=601,
                    appointment_id=501,
                    donation_type=DonationType.WHOLE_BLOOD,
                    status=DonationStatus.COMPLETED,
                    collected_at=current_start + timedelta(hours=2),
                    volume_ml=900,
                    collected_by=73,
                    bag_lot_number="DASHBOARD-CURRENT",
                ),
                Donations(
                    id=602,
                    appointment_id=501,
                    donation_type=DonationType.WHOLE_BLOOD,
                    status=DonationStatus.COMPLETED,
                    collected_at=previous_start + timedelta(hours=2),
                    volume_ml=450,
                    collected_by=73,
                    bag_lot_number="DASHBOARD-PREVIOUS",
                ),
                Donations(
                    id=603,
                    appointment_id=501,
                    donation_type=DonationType.WHOLE_BLOOD,
                    status=DonationStatus.ABORTED,
                    collected_at=current_start + timedelta(hours=3),
                    volume_ml=4500,
                    collected_by=73,
                    bag_lot_number="DASHBOARD-ABORTED",
                ),
                Donations(
                    id=604,
                    appointment_id=501,
                    donation_type=DonationType.WHOLE_BLOOD,
                    status=DonationStatus.STARTED,
                    collected_at=current_start + timedelta(hours=4),
                    volume_ml=450,
                    collected_by=73,
                    bag_lot_number="DASHBOARD-STARTED",
                )
            ]
        )
        session.commit()

        response = client.get("/api/bloodbank/dashboard?period=today&bank_id=21")
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["donation_activity"]["units_collected"] == 3.0
        assert data["donation_activity"]["change_percent"] == 200.0
        assert data["donation_activity"]["daily"][0]["units"] == 3.0
        assert data["metrics"]["total_units_change_percent"] == 200.0
        assert data["metrics"]["registered_donors_change_percent"] == 100.0
        assert data["recent_donations"][0]["donation"]["id"] == 604
        assert data["recent_donations"][0]["donation"]["status"] == "STARTED"
        assert data["recent_donations"][0]["donor"]["display_name"] == "Jordan Donor"
        assert data["recent_donations"][0]["blood_group_label"] == "O+"
    finally:
        session.close()
        engine.dispose()


def test_soft_deleted_data_is_excluded_and_empty_bank_returns_zeroes():
    engine, session, client = create_dashboard_client()
    try:
        add_unit(session, 1, is_deleted=True)
        add_client_and_donor(
            session,
            301,
            401,
            "Deleted",
            datetime.now(timezone.utc).replace(tzinfo=None),
        )
        donor = session.get(Donors, 401)
        donor.client.person.deleted_at = datetime.now(timezone.utc).replace(
            tzinfo=None
        )
        add_client_and_donor(
            session,
            302,
            402,
            "Deleted Profile",
            datetime.now(timezone.utc).replace(tzinfo=None),
        )
        session.get(Donors, 402).is_deleted = True
        session.commit()

        response = client.get("/api/bloodbank/dashboard?bank_id=21")
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["inventory"]["total_units"] == 0
        assert data["metrics"]["registered_donors"] == 0
        assert data["request_queue"] == []
        assert data["expiring_units"] == []
        assert data["recent_donations"] == []
    finally:
        session.close()
        engine.dispose()


def test_dashboard_rejects_invalid_inputs_and_unauthorized_banks():
    engine, session, client = create_dashboard_client()
    try:
        assert client.get("/api/bloodbank/dashboard?period=year").status_code == 400
        assert client.get("/api/bloodbank/dashboard?bank_id=invalid").status_code == 400
        assert client.get("/api/bloodbank/dashboard?timezone=Not/AZone").status_code == 400
        assert client.get("/api/bloodbank/dashboard?bank_id=999").status_code == 404
        assert client.get("/api/bloodbank/dashboard?bank_id=22").status_code == 403
    finally:
        session.close()
        engine.dispose()


def test_dashboard_requires_authentication():
    engine, session, client = create_dashboard_client()
    try:
        client.app.dependency_overrides.pop(get_current_active_user)
        assert client.get("/api/bloodbank/dashboard?bank_id=21").status_code == 401
    finally:
        session.close()
        engine.dispose()
