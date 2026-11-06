from unittest.mock import MagicMock

from models.client import BusinessClient
from repos.client.client_repository import ClientRepository


def test_assign_client_to_branch_adds_missing_association():
    session = MagicMock()
    session.query.return_value.filter.return_value.first.return_value = None

    ClientRepository(session)._assign_client_to_branch(client_id=7, branch_id=3)

    association = session.add.call_args.args[0]
    assert isinstance(association, BusinessClient)
    assert association.client_id == 7
    assert association.business_branch_id == 3
    assert association.is_deleted is False


def test_assign_client_to_branch_restores_existing_association():
    session = MagicMock()
    association = BusinessClient(client_id=7, business_branch_id=3, is_deleted=True)
    session.query.return_value.filter.return_value.first.return_value = association

    ClientRepository(session)._assign_client_to_branch(client_id=7, branch_id=3)

    assert association.is_deleted is False
    session.add.assert_not_called()
