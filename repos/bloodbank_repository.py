import logging
from typing import Dict, Optional, Type

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from models.client import BusinessClient, Client, Lga
from models.bloodbank import (
    Appointment,
    Bank,
    BloodRequest,
    BloodRequestItem,
    BloodUnit,
    ComponentType,
    Crossmatch,
    DonorScreening,
    Donors,
    Donations,
    Issue,
    TemperatureLog,
)
from models.auth import User


logger = logging.getLogger(__name__)


class BloodBankRepository:
    def __init__(self, session: Session):
        self.session = session

    def list_records(
        self,
        model: Type,
        skip: int = 0,
        limit: int = 100,
        bank_id: Optional[int] = None,
        unit_id: Optional[int] = None,
    ):
        query = self.session.query(model)
        if hasattr(model, "is_deleted"):
            query = query.filter(
                (model.is_deleted.is_(False)) | (model.is_deleted.is_(None))
            )
        if model is BloodUnit and bank_id is not None:
            query = query.filter(BloodUnit.bank_id == bank_id)
        if model is Crossmatch and unit_id is not None:
            query = query.filter(Crossmatch.unit_id == unit_id)
        if model is Appointment:
            query = query.options(*self._appointment_donor_load_options())
        elif model is DonorScreening:
            query = query.options(*self._screening_details_load_options())
        elif model is Donations:
            query = query.options(*self._donation_details_load_options())
        elif model is BloodRequest:
            query = query.options(*self._blood_request_details_load_options())
        elif model is Issue:
            query = query.options(*self._issue_details_load_options())
        elif model is ComponentType:
            query = query.options(joinedload(ComponentType.product))
        elif model is BloodUnit:
            query = query.options(
                joinedload(BloodUnit.component).joinedload(ComponentType.product),
            )
        return (
            query.order_by(*model.__table__.primary_key.columns)
            .offset(skip)
            .limit(limit)
            .all()
        )

    def list_temperature_logs_for_bank(
        self, bank_id: int, skip: int = 0, limit: int = 100
    ):
        bank_exists = (
            self.session.query(Bank.id)
            .filter(
                Bank.id == bank_id,
                (Bank.is_deleted.is_(False)) | (Bank.is_deleted.is_(None)),
            )
            .first()
        )
        if bank_exists is None:
            return None

        return (
            self.session.query(TemperatureLog)
            .filter(TemperatureLog.location_id == bank_id)
            .order_by(TemperatureLog.recorded_at.desc(), TemperatureLog.log_id.desc())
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
        if model is Appointment:
            query = query.options(*self._appointment_donor_load_options())
        elif model is DonorScreening:
            query = query.options(*self._screening_details_load_options())
        elif model is Donations:
            query = query.options(*self._donation_details_load_options())
        elif model is BloodRequest:
            query = query.options(*self._blood_request_details_load_options())
        elif model is Issue:
            query = query.options(*self._issue_details_load_options())
        elif model is ComponentType:
            query = query.options(joinedload(ComponentType.product))
        elif model is BloodUnit:
            query = query.options(
                joinedload(BloodUnit.component).joinedload(ComponentType.product),
            )
        return query.one_or_none()

    @staticmethod
    def _appointment_donor_load_options():
        return (
            joinedload(Appointment.donor)
            .joinedload(Donors.client)
            .joinedload(Client.person),
            joinedload(Appointment.donor)
            .joinedload(Donors.client)
            .joinedload(Client.occupation),
            joinedload(Appointment.donor)
            .joinedload(Donors.client)
            .joinedload(Client.lga)
            .joinedload(Lga.state),
            joinedload(Appointment.donor)
            .joinedload(Donors.client)
            .selectinload(Client.privacy_settings),
            joinedload(Appointment.screening),
        )

    @staticmethod
    def _screening_details_load_options():
        return (
            joinedload(DonorScreening.donor)
            .joinedload(Donors.client)
            .joinedload(Client.person),
            joinedload(DonorScreening.donor)
            .joinedload(Donors.client)
            .joinedload(Client.occupation),
            joinedload(DonorScreening.donor)
            .joinedload(Donors.client)
            .joinedload(Client.lga)
            .joinedload(Lga.state),
            joinedload(DonorScreening.donor)
            .joinedload(Donors.client)
            .selectinload(Client.privacy_settings),
            joinedload(DonorScreening.appointment),
            joinedload(DonorScreening.test_booking),
        )

    @staticmethod
    def _donation_details_load_options():
        return (
            joinedload(Donations.collector).joinedload(User.person),
            joinedload(Donations.appointment)
            .joinedload(Appointment.donor)
            .joinedload(Donors.client)
            .joinedload(Client.person),
            joinedload(Donations.appointment)
            .joinedload(Appointment.donor)
            .joinedload(Donors.client)
            .joinedload(Client.occupation),
            joinedload(Donations.appointment)
            .joinedload(Appointment.donor)
            .joinedload(Donors.client)
            .joinedload(Client.lga)
            .joinedload(Lga.state),
            joinedload(Donations.appointment)
            .joinedload(Appointment.donor)
            .joinedload(Donors.client)
            .selectinload(Client.privacy_settings),
        )

    @staticmethod
    def _blood_request_details_load_options():
        return (
            joinedload(BloodRequest.client).joinedload(Client.person),
            joinedload(BloodRequest.client).joinedload(Client.occupation),
            joinedload(BloodRequest.client).joinedload(Client.lga).joinedload(Lga.state),
            joinedload(BloodRequest.client).selectinload(Client.privacy_settings),
            joinedload(BloodRequest.requested_by_user).joinedload(User.person),
            selectinload(BloodRequest.items).joinedload(
                BloodRequestItem.component_type
            ),
            selectinload(BloodRequest.crossmatches)
            .joinedload(Crossmatch.blood_unit)
            .joinedload(BloodUnit.component)
            .joinedload(ComponentType.product),
            selectinload(BloodRequest.crossmatches)
            .joinedload(Crossmatch.performed_by_user)
            .joinedload(User.person),
        )

    @staticmethod
    def _issue_details_load_options():
        return (
            joinedload(Issue.user_issued_by).joinedload(User.person),
            selectinload(Issue.items),
        )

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
            logger.error("Blood bank database integrity error: %s", exc.orig)
            self.session.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="The record conflicts with existing data or a related record",
            ) from exc
