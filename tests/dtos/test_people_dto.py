import base64
from datetime import date

import pytest

from dtos.people import ClientDTO
from models.client import MaritalStatus


@pytest.mark.parametrize(
    "photo_value",
    [
        base64.b64encode(b"\x89PNG\r\n\x1a\n\x00\xff").decode("ascii"),
        "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n\x00\xff").decode("ascii"),
    ],
)
def test_client_dto_decodes_and_serializes_base64_photo(photo_value):
    photo = b"\x89PNG\r\n\x1a\n\x00\xff"
    client = ClientDTO(
        marital_status=MaritalStatus.Single,
        date_of_birth=date(2000, 1, 1),
        blood_group=None,
        address=None,
        photo=photo_value,
    )

    assert client.photo == photo
    assert client.model_dump(mode="json")["photo"] == base64.b64encode(photo).decode("ascii")


def test_client_dto_rejects_invalid_base64_data_uri():
    with pytest.raises(ValueError, match="invalid base64"):
        ClientDTO(
            marital_status=MaritalStatus.Single,
            date_of_birth=date(2000, 1, 1),
            blood_group=None,
            address=None,
            photo="data:image/png;base64,not-valid-base64!",
        )
