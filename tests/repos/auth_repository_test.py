import os
from unittest.mock import MagicMock

os.environ.setdefault("DATABASE_URL", "postgresql://localhost:5432/testdb")

from dtos.auth import AccountDTO
from dtos.people import PersonDTO
from models.auth import BusinessUser
from models.client import Person, Sex
from repos.auth_repository import UserRepository


def test_register_user_adds_user_to_requested_branch():
    session = MagicMock()

    def assign_person_id(entity):
        if isinstance(entity, Person):
            entity.id = 7

    session.add.side_effect = assign_person_id
    account = AccountDTO(
        username="new-user",
        person=PersonDTO(
            first_name="New",
            last_name="User",
            sex=Sex.Female,
            phone="12345678901",
        ),
    )

    result = UserRepository(session).register_user(account, branch_id=42)

    membership = next(
        call.args[0]
        for call in session.add.call_args_list
        if isinstance(call.args[0], BusinessUser)
    )
    assert membership.business_branch_id == 42
    assert membership.user.username == "new-user"
    assert result.username == "new-user"
    session.commit.assert_called_once()
