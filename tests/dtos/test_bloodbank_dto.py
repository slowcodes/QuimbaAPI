from datetime import date, datetime

import pytest
from pydantic import ValidationError

from dtos.bloodbank import (
    AppointmentReadDTO,
    BLOOD_BANK_CREATE_DTOS,
    BLOOD_BANK_READ_DTOS,
    BLOOD_BANK_UPDATE_DTOS,
    DonorReadDTO,
)
from models.bloodbank import (
    Appointment,
    BloodGroup,
    Crossmatch,
    DonationStatus,
    DonationType,
    DonorScreening,
    Donors,
    RhFactor,
)
from models.client import Client, MaritalStatus, Person, Sex


def test_appointment_create_dto_does_not_accept_created_at():
    appointment_create_dto = BLOOD_BANK_CREATE_DTOS["appointments"]

    assert "scheduled_at" in appointment_create_dto.model_fields
    assert "created_at" not in appointment_create_dto.model_fields
    appointment_create_dto.model_validate(
        {
            "donor_id": 1,
            "branch_id": 1,
            "scheduled_at": datetime(2026, 11, 13, 9),
            "donation_type": DonationType.WHOLE_BLOOD,
        }
    )
    assert Appointment.__table__.c.status.default.arg is DonationStatus.STARTED
    with pytest.raises(ValidationError):
        appointment_create_dto.model_validate(
            {
                "donor_id": 1,
                "branch_id": 1,
                "scheduled_at": datetime(2026, 11, 13, 9),
                "donation_type": DonationType.WHOLE_BLOOD,
                "status": DonationStatus.STARTED,
                "created_at": datetime(2026, 11, 1, 9),
            }
        )


def test_blood_request_create_dto_accepts_items_without_request_id():
    request_create_dto = BLOOD_BANK_CREATE_DTOS["requests"]
    payload = request_create_dto.model_validate(
        {
            "blood_group": BloodGroup.O,
            "rh_factor": RhFactor.POS,
            "urgency_level": "ROUTINE",
            "status": DonationStatus.STARTED,
            "requested_at": datetime(2026, 11, 14, 9),
            "needed_by": datetime(2026, 11, 15, 9),
            "items": [
                {
                    "component_type_id": 1,
                    "abo_group": BloodGroup.O,
                    "rh_factor": RhFactor.POS,
                    "quantity": 2,
                    "require_irradiated": False,
                    "require_leukoreduced": True,
                    "require_cmv_negative": False,
                }
            ],
        }
    )

    assert len(payload.items) == 1
    assert payload.items[0].quantity == 2
    with pytest.raises(ValidationError):
        request_create_dto.model_validate(
            {
                "blood_group": BloodGroup.O,
                "rh_factor": RhFactor.POS,
                "urgency_level": "ROUTINE",
                "status": DonationStatus.STARTED,
                "requested_at": datetime(2026, 11, 14, 9),
                "needed_by": datetime(2026, 11, 15, 9),
                "items": [
                    {
                        "request_id": 99,
                        "component_type_id": 1,
                        "abo_group": BloodGroup.O,
                        "rh_factor": RhFactor.POS,
                        "quantity": 2,
                        "require_irradiated": False,
                        "require_leukoreduced": True,
                        "require_cmv_negative": False,
                    }
                ],
            }
        )


def test_blood_request_response_includes_items():
    request_read_dto = BLOOD_BANK_READ_DTOS["requests"]

    assert {"items", "client", "crossmatches", "requested_by_user"} <= set(
        request_read_dto.model_fields
    )


def test_test_booking_id_belongs_to_donor_screening_dtos():
    screening_create_dto = BLOOD_BANK_CREATE_DTOS["donor-screenings"]
    screening_read_dto = BLOOD_BANK_READ_DTOS["donor-screenings"]
    donation_create_dto = BLOOD_BANK_CREATE_DTOS["donations"]
    donation_read_dto = BLOOD_BANK_READ_DTOS["donations"]

    assert "appointment_id" in screening_create_dto.model_fields
    assert "appointment_id" in screening_read_dto.model_fields
    assert "donation_id" not in screening_create_dto.model_fields
    assert "donation_id" not in screening_read_dto.model_fields
    assert "test_booking_id" in screening_create_dto.model_fields
    assert "test_booking_id" in screening_read_dto.model_fields
    assert "test_booking_id" not in donation_create_dto.model_fields
    assert "test_booking_id" not in donation_read_dto.model_fields


def test_component_type_product_is_in_create_update_and_read_dtos():
    create_dto = BLOOD_BANK_CREATE_DTOS["component-types"]
    update_dto = BLOOD_BANK_UPDATE_DTOS["component-types"]
    read_dto = BLOOD_BANK_READ_DTOS["component-types"]

    assert not create_dto.model_fields["product_id"].is_required()
    assert "product_id" in update_dto.model_fields
    assert read_dto.model_fields["product_id"].annotation == int | None
    assert "product" in create_dto.model_fields
    assert "product" in read_dto.model_fields
    assert "product_id" not in BLOOD_BANK_CREATE_DTOS["units"].model_fields


def test_screened_by_is_not_client_managed():
    screening_create_dto = BLOOD_BANK_CREATE_DTOS["donor-screenings"]
    screening_update_dto = BLOOD_BANK_UPDATE_DTOS["donor-screenings"]

    assert "screened_by" not in screening_create_dto.model_fields
    assert "screened_by" not in screening_update_dto.model_fields
    with pytest.raises(ValidationError):
        screening_create_dto.model_validate(
            {
                "donor_id": 1,
                "screening_date": datetime(2026, 11, 15, 8, 30),
                "screened_by": 99,
                "screened_at": datetime(2026, 11, 15, 8, 45),
                "is_eligible": True,
                "vitals_checked": True,
            }
        )


def test_donation_collector_is_not_client_managed():
    donation_create_dto = BLOOD_BANK_CREATE_DTOS["donations"]
    donation_update_dto = BLOOD_BANK_UPDATE_DTOS["donations"]

    assert "appointment_id" in donation_create_dto.model_fields
    assert "donor_id" not in donation_create_dto.model_fields
    assert "collected_by" not in donation_create_dto.model_fields
    assert "collected_by" not in donation_update_dto.model_fields
    assert "bag_lot_number" in donation_create_dto.model_fields
    with pytest.raises(ValidationError):
        donation_create_dto.model_validate(
            {
                "appointment_id": 1,
                "donation_type": DonationType.WHOLE_BLOOD,
                "status": DonationStatus.STARTED,
                "collected_at": datetime(2026, 11, 15, 9),
                "volume_ml": 450,
                "bag_lot_number": "LOT-2026-001",
                "collected_by": 99,
            }
        )


def test_crossmatch_performer_is_server_managed():
    crossmatch_create_dto = BLOOD_BANK_CREATE_DTOS["crossmatches"]
    crossmatch_update_dto = BLOOD_BANK_UPDATE_DTOS["crossmatches"]

    assert "unit_id" in crossmatch_create_dto.model_fields
    assert "is_compatible" in crossmatch_create_dto.model_fields
    assert "performed_by" not in crossmatch_create_dto.model_fields
    assert "performed_by" not in crossmatch_update_dto.model_fields
    with pytest.raises(ValidationError):
        crossmatch_create_dto.model_validate(
            {
                "performed_at": datetime(2026, 11, 18, 1),
                "method": "Serologic",
                "is_compatible": True,
                "performed_by": 99,
            }
        )

    performed_by_foreign_key = next(
        iter(Crossmatch.__table__.c.performed_by.foreign_keys)
    )
    assert performed_by_foreign_key.target_fullname == "users.id"


def test_issue_recipient_is_free_text_and_issuer_is_server_managed():
    issue_create_dto = BLOOD_BANK_CREATE_DTOS["issues"]
    issue_update_dto = BLOOD_BANK_UPDATE_DTOS["issues"]
    issue_read_dto = BLOOD_BANK_READ_DTOS["issues"]

    assert issue_create_dto.model_fields["received_by"].annotation == str | None
    assert "items" in issue_create_dto.model_fields
    assert "items" in issue_read_dto.model_fields
    assert "sales_service_id" not in issue_create_dto.model_fields
    assert "sales_service_id" not in issue_read_dto.model_fields
    assert "issued_by" not in issue_create_dto.model_fields
    assert "issued_by" not in issue_update_dto.model_fields
    assert "user_issued_by" in issue_read_dto.model_fields

    issue_create_dto.model_validate(
        {
            "received_by": "Jane Recipient",
            "issued_at": datetime(2026, 11, 19, 9),
            "items": [{"unit_id": 321}],
        }
    )
    with pytest.raises(ValidationError):
        issue_create_dto.model_validate(
            {
                "received_by": "Jane Recipient",
                "issued_at": datetime(2026, 11, 19, 9),
            }
        )
    with pytest.raises(ValidationError):
        issue_create_dto.model_validate(
            {
                "received_by": "Jane Recipient",
                "issued_at": datetime(2026, 11, 19, 9),
                "items": [{"unit_id": 321}],
                "sales_service_id": 42,
            }
        )
    with pytest.raises(ValidationError):
        issue_create_dto.model_validate(
            {
                "received_by": "Jane Recipient",
                "issued_at": datetime(2026, 11, 19, 9),
                "items": [{"unit_id": 321}],
                "issued_by": 99,
            }
        )


def test_donor_response_includes_client_and_person_details():
    person = Person(
        first_name="Sample",
        last_name="Donor",
        sex=Sex.Female,
        phone="12345678901",
    )
    client = Client(
        id=2,
        marital_status=MaritalStatus.Single,
        date_of_birth=date(1990, 1, 1),
        blood_group="O+",
        address="Sample address",
        person=person,
    )
    donor = Donors(
        id=1,
        client_id=2,
        blood_group=BloodGroup.O,
        rh_factor=RhFactor.POS,
        status=DonationStatus.COMPLETED,
        verified_bg_rh="O+",
        client=client,
    )

    response = DonorReadDTO.model_validate(donor)

    assert response.client.id == 2
    assert response.client.date_of_birth == date(1990, 1, 1)
    assert response.client.person.first_name == "Sample"
    assert response.client.person.last_name == "Donor"
    assert response.client.person.phone == "12345678901"


def test_appointment_response_includes_complete_donor_details():
    person = Person(
        first_name="Sample",
        last_name="Donor",
        sex=Sex.Female,
        phone="12345678901",
    )
    client = Client(
        id=2,
        marital_status=MaritalStatus.Single,
        date_of_birth=date(1990, 1, 1),
        blood_group="O+",
        address="Sample address",
        person=person,
    )
    donor = Donors(
        id=1,
        client_id=2,
        blood_group=BloodGroup.O,
        rh_factor=RhFactor.POS,
        status=DonationStatus.COMPLETED,
        verified_bg_rh="O+",
        client=client,
    )
    appointment = Appointment(
        appointment_id=1,
        donor_id=1,
        branch_id=1,
        scheduled_at=datetime(2026, 11, 13, 9),
        donation_type=DonationType.WHOLE_BLOOD,
        status=DonationStatus.STARTED,
        created_at=datetime(2026, 11, 1, 9),
        donor=donor,
        screening=DonorScreening(
            id=5,
            donor_id=1,
            screening_date=datetime(2026, 11, 13, 8),
            appointment_id=1,
            screened_by=73,
            screened_at=datetime(2026, 11, 13, 8, 15),
            is_eligible=True,
            vitals_checked=True,
        ),
    )

    response = AppointmentReadDTO.model_validate(appointment)

    assert response.donor.id == 1
    assert response.donor.client.id == 2
    assert response.donor.client.date_of_birth == date(1990, 1, 1)
    assert response.donor.client.person.first_name == "Sample"
    assert response.donor.client.person.last_name == "Donor"
    assert response.donor.client.person.phone == "12345678901"
    assert response.screening.id == 5
