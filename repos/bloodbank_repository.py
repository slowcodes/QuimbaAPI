from typing import Dict, Optional, Type

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from models.client import BusinessClient, Client, Lga
from models.bloodbank import Donors


class BloodBankRepository:
    def __init__(self, session: Session):
        self.session = session

    def list_records(self, model: Type, skip: int = 0, limit: int = 100):
        query = self.session.query(model)
        if hasattr(model, "is_deleted"):
            query = query.filter(
                (model.is_deleted.is_(False)) | (model.is_deleted.is_(None))
            )
        return (
            query.order_by(*model.__table__.primary_key.columns)
            .offset(skip)
            .limit(limit)
            .all()
        )

    def list_donors(
        self, skip: int = 0, limit: int = 100, branch_id: Optional[int] = None
    ):
        query = (
            self.session.query(Donors)
            .filter(
                (Donors.is_deleted.is_(False)) | (Donors.is_deleted.is_(None))
            )
            .options(
                joinedload(Donors.client).joinedload(Client.person),
                joinedload(Donors.client).joinedload(Client.occupation),
                joinedload(Donors.client).joinedload(Client.lga).joinedload(Lga.state),
                joinedload(Donors.client).selectinload(Client.privacy_settings),
            )
        )
        if branch_id is not None:
            query = (
                query.join(Donors.client)
                .join(BusinessClient, BusinessClient.client_id == Client.id)
                .filter(
                    BusinessClient.business_branch_id == branch_id,
                    BusinessClient.is_deleted.is_(False),
                )
                .distinct()
            )

        return query.order_by(Donors.id).offset(skip).limit(limit).all()

    def get_record(self, model: Type, primary_key: Dict[str, int]):
        query = self.session.query(model).filter_by(**primary_key)
        if hasattr(model, "is_deleted"):
            query = query.filter(
                (model.is_deleted.is_(False)) | (model.is_deleted.is_(None))
            )
        return query.one_or_none()

    def create_record(self, model: Type, values: dict):
        record = model(**values)
        self.session.add(record)
        self._commit()
        self.session.refresh(record)
        return record

    def update_record(self, model: Type, primary_key: Dict[str, int], values: dict):
        if not values:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="At least one field must be provided",
            )
        record = self.get_record(model, primary_key)
        if record is None:
            return None
        for field, value in values.items():
            setattr(record, field, value)
        self._commit()
        self.session.refresh(record)
        return record

    def delete_record(self, model: Type, primary_key: Dict[str, int]) -> bool:
        record = self.get_record(model, primary_key)
        if record is None:
            return False
        if hasattr(record, "is_deleted"):
            record.is_deleted = True
        else:
            self.session.delete(record)
        self._commit()
        return True

    def _commit(self) -> None:
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="The record conflicts with existing data or a related record",
            ) from exc
