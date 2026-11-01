from typing import List

from sqlalchemy import select
from sqlalchemy.orm import Session

from dtos.business import BusinessBranchDTO, UserBusinessDTO
from models.auth import BusinessUser
from models.business import Business, BusinessBranch


class BusinessRepository:
    def __init__(self, session: Session):
        self.session = session

    def get_user_businesses(self, user_id: int) -> List[UserBusinessDTO]:
        user_business_ids = (
            select(BusinessBranch.business_id)
            .join(BusinessUser, BusinessUser.business_branch_id == BusinessBranch.id)
            .filter(
                BusinessUser.user_id == user_id,
                BusinessBranch.deleted_at.is_(None),
            )
        )
        rows = (
            self.session.query(Business, BusinessBranch)
            .join(BusinessBranch, BusinessBranch.business_id == Business.id)
            .filter(
                Business.id.in_(user_business_ids),
                Business.deleted_at.is_(None),
                BusinessBranch.deleted_at.is_(None),
            )
            .order_by(Business.id, BusinessBranch.id)
            .all()
        )

        businesses = {}
        for business, branch in rows:
            business_data = businesses.setdefault(
                business.id,
                {
                    "id": business.id,
                    "business_name": business.business_name,
                    "rc_number": business.rc_number,
                    "branches": [],
                },
            )
            business_data["branches"].append(BusinessBranchDTO.model_validate(branch))

        return [UserBusinessDTO.model_validate(data) for data in businesses.values()]
