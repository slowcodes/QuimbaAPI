import os
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

os.environ.setdefault("DATABASE_URL", "sqlite://")

from models.client import BusinessBranchReferral, Referral
from repos.client.referral_repository import ReferralRepository


def test_create_persists_referral_branch_association():
    db = MagicMock()

    def assign_referral_id():
        db.add.call_args.args[0].id = 12

    db.flush.side_effect = assign_referral_id
    result = ReferralRepository(db).create(person_id=7, branch_id=3)

    assert result.id == 12
    assert result.person_id == 7
    added_association = db.add.call_args_list[1].args[0]
    assert isinstance(added_association, BusinessBranchReferral)
    assert added_association.business_branch_id == 3
    assert added_association.referral_id == 12
    db.commit.assert_called_once()


def test_get_referral_by_id_filters_by_branch():
    db = MagicMock()
    query = db.query.return_value
    query.join.return_value = query
    query.filter.return_value = query
    referral = Referral(id=12, person_id=7)
    query.first.return_value = referral

    result = ReferralRepository(db).get_referral_by_id(12, branch_id=3)

    assert result is referral
    assert any(
        clause.compare(BusinessBranchReferral.business_branch_id == 3)
        for call in query.filter.call_args_list
        for clause in call.args
    )


def test_branch_access_is_required():
    db = MagicMock()
    db.query.return_value.join.return_value.filter.return_value.first.return_value = (
        None
    )

    with pytest.raises(HTTPException) as exc_info:
        ReferralRepository(db).assert_user_has_branch(user_id=8, branch_id=3)

    assert exc_info.value.status_code == 403
