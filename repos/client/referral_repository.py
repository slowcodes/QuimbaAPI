from sqlalchemy.orm import Session, joinedload
from typing import List, Optional
from datetime import datetime
from fastapi import HTTPException, status

from dtos.people import ReferralDTO, ReferralResponseDTO
from dtos.transaction import ReferredTransactionDTO
from models.auth import BusinessUser
from models.business import BusinessBranch
from models.client import BusinessBranchReferral, Referral, Person
from models.transaction import ReferredTransaction


class ReferralRepository:
    def __init__(self, db: Session):
        self.db = db

    def assert_user_has_branch(self, user_id: int, branch_id: int) -> None:
        has_access = (
            self.db.query(BusinessUser.id)
            .join(
                BusinessBranch,
                BusinessBranch.id == BusinessUser.business_branch_id,
            )
            .filter(
                BusinessUser.user_id == user_id,
                BusinessBranch.id == branch_id,
                BusinessBranch.deleted_at.is_(None),
            )
            .first()
        )
        if has_access is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot access this branch",
            )

    def _branch_referrals(self, branch_id: int):
        return (
            self.db.query(Referral)
            .join(
                BusinessBranchReferral,
                BusinessBranchReferral.referral_id == Referral.id,
            )
            .filter(BusinessBranchReferral.business_branch_id == branch_id)
        )

    def create(self, person_id: int, branch_id: int) -> ReferralDTO:
        """Create a referral and associate it with its business branch."""
        referral = Referral(person_id=person_id)
        self.db.add(referral)
        self.db.flush()
        self.db.add(
            BusinessBranchReferral(
                business_branch_id=branch_id,
                referral_id=referral.id,
            )
        )
        self.db.commit()
        self.db.refresh(referral)
        return ReferralDTO.from_orm(referral)

    def get_referral_by_id(
        self, referral_id: int, branch_id: int
    ) -> Optional[Referral]:
        """Retrieve an active referral belonging to the specified branch."""
        return (
            self._branch_referrals(branch_id)
            .filter(
                Referral.id == referral_id,
                Referral.deleted_at.is_(None),
            )
            .first()
        )

    def list(self, branch_id: int) -> List[Referral]:
        """Get active referrals belonging to a branch."""
        return (
            self._branch_referrals(branch_id)
            .options(joinedload(Referral.person))
            .filter(Referral.deleted_at.is_(None))
            .all()
        )

    def update_referral(
        self, referral_id: int, branch_id: int, referral_data: ReferralDTO
    ) -> Optional[ReferralDTO]:
        """Update an existing referral and its person record."""
        referral = self.get_referral_by_id(referral_id, branch_id)
        if not referral:
            return None

        if referral_data.person_id is not None and referral_data.person_id != referral.person_id:
            person = (
                self.db.query(Person)
                .filter(Person.id == referral_data.person_id, Person.deleted_at.is_(None))
                .first()
            )
            if not person:
                raise ValueError("Person not found")
            referral.person_id = referral_data.person_id

        if referral_data.person is not None:
            person = (
                self.db.query(Person)
                .filter(Person.id == referral.person_id, Person.deleted_at.is_(None))
                .first()
            )
            if not person:
                raise ValueError("Person not found")
            payload = referral_data.person.dict(exclude_unset=True)
            for field in ("title", "first_name", "middle_name", "last_name", "sex", "email", "phone"):
                if field in payload and payload[field] is not None:
                    setattr(person, field, payload[field])

        referral.updated_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(referral)
        return ReferralDTO.from_orm(referral)

    def soft_delete(self, referral_id: int, branch_id: int) -> bool:
        """Soft delete a referral (mark as deleted)."""
        referral = self.get(referral_id, branch_id)
        if not referral:
            return False
        referral.deleted_at = datetime.utcnow()
        self.db.commit()
        return True

    def delete_permanently(self, referral_id: int, branch_id: int) -> bool:
        """Permanently delete a referral belonging to the specified branch."""
        referral = (
            self._branch_referrals(branch_id)
            .filter(Referral.id == referral_id)
            .first()
        )
        if not referral:
            return False
        self.db.delete(referral)
        self.db.commit()
        return True

    def get_all_referrals(
        self,
        branch_id: int,
        skip: int = 0,
        limit: int = 10,
        search_text: str = "",
    ) -> ReferralResponseDTO:
        """Retrieve active referrals for one branch with optional search and pagination."""

        query = self._branch_referrals(branch_id).filter(
            Referral.deleted_at.is_(None)
        )
        if search_text:
            query = query.join(Person, Person.id == Referral.person_id).filter(
                Person.first_name.ilike(f"%{search_text}%")
                | Person.last_name.ilike(f"%{search_text}%")
                | Person.middle_name.ilike(f"%{search_text}%")
                | Person.phone.ilike(f"%{search_text}%")
            )

        counter = query.count()
        referrals = query.offset(skip).limit(limit).all()

        return ReferralResponseDTO(
            data=[ReferralDTO.from_orm(ref) for ref in referrals],
            total=counter,
        )

    def get_active_referrals(
        self, branch_id: int, skip: int = 0, limit: int = 10
    ) -> List[Referral]:
        """Retrieve active referrals for one branch with pagination."""
        return (
            self._branch_referrals(branch_id)
            .options(joinedload(Referral.person))
            .filter(Referral.deleted_at.is_(None))
            .offset(skip)
            .limit(limit)
            .all()
        )

    def get(self, referral_id: int, branch_id: int):
        return self.get_referral_by_id(referral_id, branch_id)

    def get_all(self, skip: int = 0, limit: int = 100):
        return self.db.query(ReferredTransaction).offset(skip).limit(limit).all()

    def create_referred_transaction(self, transaction_data: ReferredTransactionDTO):
        print('referral passes to method',transaction_data)
        db_transaction = ReferredTransaction(
            transaction_id=transaction_data.transaction_id,
            referral_id=transaction_data.referral_id
        )
        self.db.add(db_transaction)
        self.db.commit()
        self.db.refresh(db_transaction)
        return db_transaction

    def get_referred_transaction_referral(
        self, transaction_id: int, branch_id: int
    ):
        cols = [
            ReferredTransaction.transaction_id,
            Referral.id,
            Person.first_name,
            Person.last_name,
            Person.middle_name,
            ReferredTransaction.status
        ]
        rs = self.db.query(*cols).select_from(Referral)\
            .join(
                BusinessBranchReferral,
                BusinessBranchReferral.referral_id == Referral.id,
            ) \
            .join(Person, Person.id == Referral.person_id) \
            .join(ReferredTransaction, ReferredTransaction.referral_id == Referral.id) \
            .filter(
                ReferredTransaction.transaction_id == transaction_id,
                BusinessBranchReferral.business_branch_id == branch_id,
                Referral.deleted_at.is_(None),
            ).first()
        if rs:
            return {
                'first_name': rs.first_name,
                'last_name': rs.last_name,
                'middle_name': rs.middle_name,
                'referral_id': rs.id,
                'status': rs.status
            }
        return None

    def get_referred_transaction(self, transaction_id: int):
        return self.db.query(ReferredTransaction).filter(ReferredTransaction.id == transaction_id).first()

    def get_all_referred_transaction(self, skip: int = 0, limit: int = 100):
        return self.db.query(ReferredTransaction).offset(skip).limit(limit).all()
