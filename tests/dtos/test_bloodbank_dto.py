from datetime import date

from dtos.bloodbank import DonorReadDTO
from models.bloodbank import BloodGroup, DonationStatus, Donors, RhFactor
from models.client import Client, MaritalStatus, Person, Sex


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
