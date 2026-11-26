from collections import defaultdict
from typing import Optional, Type, TypeVar
from datetime import date, datetime

from sqlalchemy import select, or_, and_, func, String
from sqlalchemy.orm import Session, joinedload

from db import Base
from dtos.consultant import ConsultationQueueDTO
from dtos.lab import DateFilterDTO, LabServicesQueueDTO, LabResultByQueueDTO
from dtos.people import BasicClientDTO
from dtos.pharmacy.dispensed import DispensedPrescriptionRead
from dtos.sales import BusinessSalesRead
from dtos.transaction import TransactionDTO, TransactionPackageDTO, ReferredTransactionSettlementResponseDTO
from models.auth import User
from models.client import Person, Client
from models.consultation import ConsultationQueue, InHours, Specialist
from models.lab.lab import (
    DynamicParameter,
    ExperimentParameter,
    ExperimentResultReading,
    LabServicesQueue,
    LabService,
    Laboratory,
    SampleResult,
)
from models.pharmacy import DispensedPrescriptionDetail, PrescriptionDetail, Drug
from models.product import Product
from models.sales import BusinessSales
from models.services.services import ServiceBooking, BookingStatus, Bundles, ServiceBookingDetail, BookingType
from models.transaction import Transaction, TransactionType, ReferredTransaction, PackageTransaction, \
    ReferredTransactionSettlement, ReferredTransactionSettlementDetail, ReferredTransactionStatus
from repos.services.service_repository import ServiceRepository
from repos.consultation.consultation_repository import ConsultationsRepository
from utils.functions import generate_transaction_id, sqlalchemy_to_dict


class TransactionRepository:

    def __init__(self, db_session: Session):
        self.db_session = db_session
        self.service_repository = ServiceRepository(self.db_session)
        self.consultations_repository = ConsultationsRepository(self.db_session)

    ModelType = TypeVar("ModelType", bound=Base)

    @staticmethod
    def _coerce_date(value) -> Optional[date]:
        if not value:
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            value = value.strip()
            if not value:
                return None
            try:
                return datetime.fromisoformat(value).date()
            except ValueError:
                return datetime.strptime(value[:10], "%Y-%m-%d").date()
        return value

    def _date_range_from_filter(self, date_filter: Optional[DateFilterDTO]) -> tuple[Optional[date], Optional[date]]:
        if not date_filter:
            return None, None

        if isinstance(date_filter, dict):
            start_date = date_filter.get("start_date")
            last_date = date_filter.get("last_date")
        else:
            start_date = getattr(date_filter, "start_date", None)
            last_date = getattr(date_filter, "last_date", None)

        return self._coerce_date(start_date), self._coerce_date(last_date)

    @staticmethod
    def _coerce_datetime(value) -> Optional[datetime]:
        if not value:
            return None
        if isinstance(value, datetime):
            return value
        if isinstance(value, date):
            return datetime.combine(value, datetime.min.time())
        if isinstance(value, str):
            value = value.strip()
            if not value:
                return None
            try:
                return datetime.fromisoformat(value)
            except ValueError:
                return datetime.strptime(value[:19], "%Y-%m-%d %H:%M:%S")
        return value

    def _datetime_range_from_filter(self, date_filter: Optional[DateFilterDTO]) -> tuple[Optional[datetime], Optional[datetime]]:
        if not date_filter:
            return None, None

        if isinstance(date_filter, dict):
            start_date = date_filter.get("start_date")
            last_date = date_filter.get("last_date")
        else:
            start_date = getattr(date_filter, "start_date", None)
            last_date = getattr(date_filter, "last_date", None)

        return self._coerce_datetime(start_date), self._coerce_datetime(last_date)

    def _apply_date_filter(self, query, column, start_date=None, last_date=None):
        start_date = self._coerce_date(start_date)
        last_date = self._coerce_date(last_date)

        if start_date and last_date:
            return query.filter(column.between(start_date, last_date))
        if start_date:
            return query.filter(column >= start_date)
        if last_date:
            return query.filter(column <= last_date)
        return query

    def _apply_datetime_filter(self, query, column, start_date=None, last_date=None):
        start_date = self._coerce_datetime(start_date)
        last_date = self._coerce_datetime(last_date)

        if start_date and last_date:
            return query.filter(column.between(start_date, last_date))
        if start_date:
            return query.filter(column >= start_date)
        if last_date:
            return query.filter(column <= last_date)
        return query

    @staticmethod
    def _dto_to_dict(dto):
        if dto is None:
            return None
        if hasattr(dto, "model_dump"):
            return dto.model_dump()
        return dto.dict()

    def get_lab_transaction_packages(self, transaction_id):
        cols = [Bundles.bundles_name,
                Bundles.bundles_desc,
                Bundles.discount,
                PackageTransaction.package_id,
                PackageTransaction.transaction_id,
                ]
        rs = self.db_session.query(*cols).select_from(PackageTransaction) \
            .join(Bundles, Bundles.id == PackageTransaction.package_id) \
            .filter(PackageTransaction.transaction_id == transaction_id).all()

        if rs is None:
            return None

        package_transactions = []
        for package in rs:
            package_transactions.append(
                {
                    'id': package.package_id,
                    'bundles_name': package.bundles_name,
                    'discount': package.discount,
                    'transaction_id': package.transaction_id,
                    'lab_collections': self.service_bundle_repository.get_service_bundle_services(package.package_id)
                }
            )
        return package_transactions

    def get_by_id(self, transaction_id: int, branch_id: Optional[int] = None) -> TransactionDTO:
        query = self.db_session.query(Transaction).options(joinedload(Transaction.package_transactions))
        if branch_id is not None:
            query = query.filter(Transaction.business_branch_id == branch_id)
        tx = (
            query.filter(Transaction.id == transaction_id)
            .first()
        )
        if tx is None:
            return None
        return self.get_list(tx, BookingType.Aggregate)

    def get_all(
            self,
            date_filter: DateFilterDTO,
            skip: int = 0,
            limit: int = 100,
            referred: bool = False,
            referral_id: Optional[int] = None,
            client_id: int = 0,
            booking_status: Optional[str] = None,
            user_id: Optional[int] = None,
            branch_id: Optional[int] = None,
    ):
        query = self.db_session.query(Transaction)

        if branch_id is not None:
            query = query.filter(Transaction.business_branch_id == branch_id)

        if user_id is not None:
            query = query.filter(Transaction.user_id == user_id)

        # --- Referral filter ---
        if referred or referral_id is not None:
            query = query.join(ReferredTransaction)
            if referred:
                query = query.filter(ReferredTransaction.referral_id.isnot(None))
            if referral_id is not None:
                query = query.filter(ReferredTransaction.referral_id == referral_id)

        start_date, last_date = self._date_range_from_filter(date_filter)
        query = self._apply_date_filter(query, Transaction.transaction_date, start_date, last_date)

        joined_service_booking = False
        if client_id != 0:
            query = query.join(ServiceBooking, ServiceBooking.transaction_id == Transaction.id) \
                         .filter(ServiceBooking.client_id == client_id)
            joined_service_booking = True

        if booking_status:
            try:
                status_value = BookingStatus(booking_status)
            except ValueError:
                status_value = booking_status
            if not joined_service_booking:
                query = query.join(ServiceBooking, ServiceBooking.transaction_id == Transaction.id)
            query = query.filter(ServiceBooking.booking_status == status_value)

        if getattr(date_filter, "status", None):
            status_value = date_filter.status
            if status_value in ("Open", "Closed"):
                query = query.filter(Transaction.transaction_status == status_value)
            # if 'all' or anything else, no status filter is applied

        # --- Count total before pagination ---
        total = query.count()

        # --- Ordering (optional but recommended) ---
        query = query.order_by(Transaction.id.desc(), Transaction.transaction_date.desc())

        # # --- Pagination ---
        if skip:
            query = query.offset(skip)
        if limit:
            query = query.limit(limit)

        # --- Execute query ---
        results = query.all()

        # --- Return structured response ---
        return {
            "data": [self.get_list(datum, BookingType.Aggregate) for datum in results],
            "total": total
        }

    def get_all_bloodbank(
            self,
            date_filter: Optional[DateFilterDTO] = None,
            skip: int = 0,
            limit: int = 100,
            user_id: Optional[int] = None,
            branch_id: Optional[int] = None,
    ):
        query = self.db_session.query(Transaction).filter(
            Transaction.sales.any(
                BusinessSales.product.has(
                    Product.blood_bank_component_types.any()
                )
            )
        )

        if branch_id is not None:
            query = query.filter(Transaction.business_branch_id == branch_id)

        if user_id is not None:
            query = query.filter(Transaction.user_id == user_id)

        start_date, last_date = self._date_range_from_filter(date_filter)
        query = self._apply_date_filter(query, Transaction.transaction_date, start_date, last_date)

        status_value = getattr(date_filter, "status", None)
        if status_value in ("Open", "Closed"):
            query = query.filter(Transaction.transaction_status == status_value)

        total = query.count()
        query = query.order_by(Transaction.id.desc(), Transaction.transaction_date.desc())
        if skip:
            query = query.offset(skip)
        if limit:
            query = query.limit(limit)

        return {
            "data": [self.get_list(transaction, BookingType.Aggregate) for transaction in query.all()],
            "total": total,
        }

    def get_daily_transactions(self, report_date: date):
        query = (
            self.db_session.query(Transaction)
            .filter(Transaction.transaction_date == report_date)
            .options(
                joinedload(Transaction.user),
                joinedload(Transaction.payment),
                joinedload(Transaction.sales_services)
                .joinedload(ServiceBooking.booking_detail)
                .joinedload(ServiceBookingDetail.price_code_rel),
                joinedload(Transaction.sales_services)
                .joinedload(ServiceBooking.booking_detail)
                .joinedload(ServiceBookingDetail.lab_service_queue)
                .joinedload(LabServicesQueue.lab_service),
                joinedload(Transaction.sales_services)
                .joinedload(ServiceBooking.booking_detail)
                .joinedload(ServiceBookingDetail.consultation_queue)
                .joinedload(ConsultationQueue.specialization),
                joinedload(Transaction.sales_services)
                .joinedload(ServiceBooking.booking_detail)
                .joinedload(ServiceBookingDetail.consultation_queue)
                .joinedload(ConsultationQueue.schedule)
                .joinedload(InHours.consultant)
                .joinedload(Specialist.user)
                .joinedload(User.person),
                joinedload(Transaction.sales_services)
                .joinedload(ServiceBooking.business_sales)
                .joinedload(BusinessSales.dispensed_prescriptions)
                .joinedload(DispensedPrescriptionDetail.prescription_detail)
                .joinedload(PrescriptionDetail.drug)
                .joinedload(Drug.product),
                joinedload(Transaction.sales_services)
                .joinedload(ServiceBooking.business_sales)
                .joinedload(BusinessSales.product),
            )
            .order_by(Transaction.transaction_time.asc(), Transaction.id.asc())
        )
        results = query.all()

        return {
            "data": [self.get_list(datum, BookingType.Aggregate) for datum in results],
            "total": len(results),
        }

    def get_all_lab(
        self,
        date_filter: Optional[DateFilterDTO] = None,
        skip: int = 0,
        limit: int = 0,
        lab_id: int = 0,
        client_id: int = 0,
        booking_status: Optional[str] = None,
        search_text: str = '',
        user_id: Optional[int] = None,
        branch_id: Optional[int] = None,
        laboratory_branch_id: Optional[int] = None,
    ):
        detail_filters = [
            ServiceBookingDetail.booking_type == BookingType.Laboratory,
            ServiceBookingDetail.lab_service_queue.has(),
        ]

        if lab_id != 0:
            detail_filters.append(
                ServiceBookingDetail.lab_service_queue.has(
                    LabServicesQueue.lab_service.has(LabService.lab_id == lab_id)
                )
            )

        if laboratory_branch_id is not None:
            detail_filters.append(
                ServiceBookingDetail.lab_service_queue.has(
                    LabServicesQueue.lab_service.has(
                        LabService.laboratory.has(Laboratory.branch_id == laboratory_branch_id)
                    )
                )
            )

        query = (
            self.db_session.query(Transaction)
            .join(ServiceBooking, ServiceBooking.transaction_id == Transaction.id)
            .filter(ServiceBooking.booking_detail.any(and_(*detail_filters)))
            .options(
                joinedload(Transaction.sales_services)
                .joinedload(ServiceBooking.booking_detail)
                .joinedload(ServiceBookingDetail.lab_service_queue)
                .joinedload(LabServicesQueue.lab_service),
                joinedload(Transaction.sales_services)
                .joinedload(ServiceBooking.booking_detail)
                .joinedload(ServiceBookingDetail.lab_service_queue)
                .joinedload(LabServicesQueue.dynamic_parameters)
                .joinedload(DynamicParameter.lab_experiment),
                joinedload(Transaction.sales_services)
                .joinedload(ServiceBooking.booking_detail)
                .joinedload(ServiceBookingDetail.lab_service_queue)
                .joinedload(LabServicesQueue.lab_result)
                .joinedload(SampleResult.experiment_readings)
                .joinedload(ExperimentResultReading.parameter)
                .joinedload(ExperimentParameter.lab_experiment)
            )
        )

        search_text = (search_text or "").strip()

        if user_id is not None:
            query = query.filter(Transaction.user_id == user_id)

        if branch_id is not None:
            query = query.filter(Transaction.business_branch_id == branch_id)

        if client_id != 0:
            query = query.filter(ServiceBooking.client_id == client_id)

        if search_text:
            query = (
                query.join(Client, Client.id == ServiceBooking.client_id)
                .join(Person, Person.id == Client.person_id)
                .filter(
                    or_(
                        Person.first_name.ilike(f"%{search_text}%"),
                        Person.last_name.ilike(f"%{search_text}%"),
                        Person.middle_name.ilike(f"%{search_text}%"),
                        func.concat(Person.first_name, " ", Person.last_name).ilike(f"%{search_text}%"),
                        Person.phone.ilike(f"%{search_text}%"),
                        func.cast(Client.date_of_birth, String).ilike(f"%{search_text}%"),
                    )
                )
            )

        if booking_status and booking_status in BookingStatus._value2member_map_:
            try:
                status_value = BookingStatus(booking_status)
            except ValueError:
                status_value = booking_status
            query = query.filter(ServiceBooking.booking_status == status_value)

        start_date, last_date = self._date_range_from_filter(date_filter)
        query = self._apply_date_filter(query, Transaction.transaction_date, start_date, last_date)

        # --- Pagination ---
        total = query.count()
        query = query.order_by(Transaction.transaction_time.desc())
        if skip:
            query = query.offset(skip)
        if limit:
            query = query.limit(limit)


        return {
            'data': [
                self.get_list(datum, BookingType.Laboratory, laboratory_branch_id)
                for datum in query.all()
            ],
            'total': total
        }

    def get_all_consultation(self, branch_id: Optional[int] = None):
        query = (
            self.db_session.query(Transaction)
            .filter(
                Transaction.sales_services.has(
                    ServiceBooking.booking_detail.any(
                        ServiceBookingDetail.consultation_queue.has()  # ✅ one-to-one → use .has()
                    )
                )
            )
            .options(
                joinedload(Transaction.sales_services)
                .joinedload(ServiceBooking.booking_detail)
                .joinedload(ServiceBookingDetail.consultation_queue)
                .joinedload(ConsultationQueue.specialization),

                joinedload(Transaction.sales_services)
                .joinedload(ServiceBooking.booking_detail)
                .joinedload(ServiceBookingDetail.consultation_queue)
                .joinedload(ConsultationQueue.schedule)
                .joinedload(InHours.consultant)
                .joinedload(Specialist.user)
                .joinedload(User.person),

                joinedload(Transaction.sales_services)
                .joinedload(ServiceBooking.booking_detail)
                .joinedload(ServiceBookingDetail.price_code_rel),
            )
        )

        if branch_id is not None:
            query = query.filter(Transaction.business_branch_id == branch_id)

        return {
            'data': [self.get_list(datum, BookingType.Appointment) for datum in query.all()],
            'total': query.count()
        }

    def get_all_dispensaries(self, branch_id: Optional[int] = None):
        query = (
            self.db_session.query(Transaction)
            .filter(
                Transaction.sales_services.has(
                    ServiceBooking.business_sales.any(
                        BusinessSales.dispensed_prescriptions.any()
                    )  # ✅ at least one business_sales record
                )
            )
            .options(
                joinedload(Transaction.sales_services)
                .joinedload(ServiceBooking.business_sales)
                .joinedload(BusinessSales.dispensed_prescriptions)
                .joinedload(DispensedPrescriptionDetail.prescription_detail)
                .joinedload(PrescriptionDetail.drug)
                .joinedload(Drug.product)
            )
        )
        if branch_id is not None:
            query = query.filter(Transaction.business_branch_id == branch_id)
        return {
            'data': [self.get_list(datum, BookingType.Dispensary) for datum in query.all()],
            'total': query.count()
        }

    def get_list(
        self,
        model: Type[ModelType],
        bookingType: BookingType,
        laboratory_branch_id: Optional[int] = None,
    ):
        lab_list = []
        dispensary_list = []
        consultation_list = []
        enrollments = []

        if model.sales_services:
            if not model.sales_services.booking_detail:
                lab_list = []
                dispensary_list = []
                consultation_list = []
                enrollments = []
            else:
                for booking_detail in model.sales_services.booking_detail:
                    if booking_detail.booking_type == BookingType.Laboratory:

                        if (
                            booking_detail.lab_service_queue
                            and (
                                laboratory_branch_id is None
                                or booking_detail.lab_service_queue.lab_service.laboratory.branch_id
                                == laboratory_branch_id
                            )
                        ):
                            lab_list.append(LabResultByQueueDTO.from_orm(
                                booking_detail.lab_service_queue
                            ))
                    elif booking_detail.booking_type == BookingType.Enrollment:
                        enrollments.append({
                            'service_id': booking_detail.service_id,
                            'service_type': booking_detail.booking_type,
                            'service_name': 'New Client Enrollment',
                            'price': booking_detail.price_code_rel.service_price,
                            'price_code': booking_detail.price_code_rel.id,
                            'ext_turn_around_time': 10
                        })
                    elif booking_detail.booking_type == BookingType.Consultation or booking_detail.booking_type == BookingType.Appointment:
                        queue = booking_detail.consultation_queue
                        consultation_details = (
                            self.consultations_repository.get_consultation_details_by_queue_id(queue.id)
                            if queue else None
                        )
                        dtl = ConsultationQueueDTO.from_orm(queue) if queue else None
                        dtl = f"Consultation - {dtl.specialization.department} with {dtl.schedule.consultant.user.person.first_name} {dtl.schedule.consultant.user.person.last_name} ({dtl.notes})" if dtl and dtl.specialization else "Consultation Service"
                        consultation_list.append({
                            'service_id': booking_detail.service_id,
                            'service_type': booking_detail.booking_type,
                            'service_name': dtl,
                            'price': booking_detail.price_code_rel.service_price,
                            'price_code': booking_detail.price_code_rel.id,
                            'ext_turn_around_time': 15,
                            'consultation_details': self._dto_to_dict(consultation_details)
                        })

            if (
                    bookingType == BookingType.Dispensary or bookingType == BookingType.Aggregate) and model.sales_services.business_sales:

                for sale in model.sales_services.business_sales:
                    dispensed = DispensedPrescriptionRead.from_orm(
                        sale.dispensed_prescriptions[0]) if sale.dispensed_prescriptions else None
                    if dispensed:
                        dispensary_list.append({
                            'pack': dispensed.sale.package.package_container,
                            'selling_price': dispensed.sale.package.sales_price_code.selling_price,
                            'quantity': dispensed.sale.quantity if dispensed else 0,
                            'product': dispensed.sale.product.product_name,
                            'prescription': {
                                'product': dispensed.prescription_detail.drug.product.product_name,
                                'form': dispensed.prescription_detail.form,
                                'frequency': dispensed.prescription_detail.frequency,
                                'duration': dispensed.prescription_detail.duration,
                                'dosage': dispensed.prescription_detail.dosage
                            } if dispensed.prescription_detail else None
                        })

        tx = TransactionDTO.from_orm(model)  # serialize to get necessary fields

        if tx.sales_services:
            tx.sales_services.lab_booking_completion = self.service_repository.get_booking_completion_status(
                tx.sales_services.id)
        tx = tx.dict()

        if not tx.get('sales_services'):
            tx['sales_services'] = {}
        sales_services = tx['sales_services']
        sales_services.setdefault('sales', [])
        included_sale_ids = {
            sale.get('id')
            for sale in sales_services['sales']
            if sale.get('id') is not None
        }
        for sale in model.sales:
            if sale.id not in included_sale_ids:
                sales_services['sales'].append(BusinessSalesRead.from_orm(sale).dict())
                included_sale_ids.add(sale.id)
        if bookingType in (
                BookingType.Consultation,
                BookingType.Appointment,
                BookingType.Aggregate):
            tx['sales_services']['consultation_services'] = consultation_list
        if bookingType == BookingType.Laboratory or bookingType == BookingType.Aggregate:
            tx['sales_services']['lab_services'] = lab_list
        if bookingType == BookingType.Dispensary or bookingType == BookingType.Aggregate:
            tx['sales_services']['dispensary_services'] = dispensary_list
        if bookingType == BookingType.Enrollment or bookingType == BookingType.Aggregate:
            tx['sales_services']['enrollment'] = enrollments

        return tx

    def get_all_enrollment(
            self, skip: int = 0, limit: int = 100, branch_id: Optional[int] = None
    ):

        query = (
            self.db_session.query(Transaction)
            .join(Transaction.sales_services)
            .join(ServiceBooking.booking_detail)
            .join(ServiceBookingDetail.business_service)
            .filter(
                ServiceBookingDetail.booking_type == BookingType.Enrollment)  # ensures there is at least one LabServicesQueue
            .options(
                joinedload(Transaction.sales_services)
                .options(
                    joinedload(ServiceBooking.booking_detail)
                    .options(
                        joinedload(ServiceBookingDetail.business_service)
                    )
                )
            )
        )

        if branch_id is not None:
            query = query.filter(Transaction.business_branch_id == branch_id)

        total = query.count()

        if skip:
            query = query.offset(skip)
        if limit:
            query = query.limit(limit)

        return {
            'data': [self.get_list(datum, BookingType.Laboratory) for datum in query.all()],
            'total': total
        }

    # generate services list
    def get_all_referred_transactions(self):
        pass

    def get_lab_service_transactions_by_lab_id(
            self, lab_id: int, start_date: Optional[str] = None,
            end_date: Optional[str] = None, branch_id: Optional[int] = None
    ):
        query = (
            self.db_session.query(Transaction)
            .join(ServiceBooking, ServiceBooking.transaction_id == Transaction.id)
            .join(ServiceBooking.booking_detail)
            .filter(
                ServiceBookingDetail.booking_type == BookingType.Laboratory,
                ServiceBookingDetail.lab_service_queue.has(
                    LabServicesQueue.lab_service.has(LabService.id == lab_id)
                )
            )
        )

        if branch_id is not None:
            query = query.filter(Transaction.business_branch_id == branch_id)

        query = self._apply_date_filter(query, Transaction.transaction_date, start_date, end_date)

        return {
            'data': [self.get_list(datum, BookingType.Laboratory) for datum in query.all()],
            'total': query.count()
        }

    def tid_exist(self, tid: int) -> bool:
        exits = self.db_session.query(Transaction).filter(Transaction.id == tid)
        if exits is not None:
            return True
        return False

    def create_transaction(self, discount: float, user_id: int, branch_id: int):
        tid = generate_transaction_id()

        continue_tid_generation = True
        while continue_tid_generation:
            continue_tid_generation = not self.tid_exist(tid)

        new_transaction = Transaction(
            id=tid, user_id=user_id, discount=discount, business_branch_id=branch_id
        )
        self.db_session.add(new_transaction)
        self.db_session.commit()

        # Serialize Transaction object into dictionary
        transaction_dict = {
            "id": new_transaction.id,
            "transaction_date": new_transaction.transaction_date.strftime('%Y-%m-%d'),
            # Serialize Transaction object into dictionary #new_transaction.transaction_date,
            "transaction_time": new_transaction.transaction_time.strftime('%Y-%m-%d %H:%M:%S'),
            "discount": new_transaction.discount,
            "user_id": new_transaction.user_id,
            "business_branch_id": new_transaction.business_branch_id,
        }
        return transaction_dict

    def create_transaction_package(self, transaction_package: TransactionPackageDTO) -> TransactionPackageDTO:
        pt = PackageTransaction(transaction_id=transaction_package.transaction_id,
                                package_id=transaction_package.package_id)
        self.db_session.add(pt)
        self.db_session.commit()
        self.db_session.refresh(pt)
        return TransactionPackageDTO.from_orm(pt)

    def get_transaction_by_id(self, transaction_id: int) -> TransactionDTO:
        return TransactionDTO.from_orm(
            self.db_session.query(Transaction).filter(Transaction.id == transaction_id).first()
        )

    def update_transaction_discount(self, transaction_id: int, new_discount: float):
        transaction = self.get_transaction_by_id(transaction_id)
        if transaction:
            transaction.discount = new_discount
            self.db_session.commit()
            return transaction
        return None

    def delete_transaction(self, transaction_id: int):
        transaction = self.get_transaction_by_id(transaction_id)
        if transaction:
            self.db_session.delete(transaction)
            self.db_session.commit()
            return transaction
        return None

    def get_clients_with_open_transactions(self,
                                           limit: int = 100, skip: int = 0,
                                           branch_id: Optional[int] = None):
        stmt = (
            select(Client, Transaction)
            .join(ServiceBooking, Client.id == ServiceBooking.client_id)
            .join(Transaction, ServiceBooking.transaction_id == Transaction.id)
            .where(Transaction.transaction_status == TransactionType.Open)
        )

        if branch_id is not None:
            stmt = stmt.where(Transaction.business_branch_id == branch_id)

        rows = self.db_session.execute(stmt).all()

        # Group transactions per user
        grouped = defaultdict(list)
        for client, transaction in rows:
            grouped[client].append(transaction)

        results = []
        for client, transactions in grouped.items():
            results.append({
                "client": BasicClientDTO.from_orm(client),
                "transactions": [
                    self.get_list(t, BookingType.Aggregate)
                    for t in transactions
                ]
            })

        return results

    def get_settlement(
            self,
            limit: int,
            skip: int,
            start_date: str = '',
            last_date: str = '',
            referral_id: int = 0,
            search_text: str = ''
    ):
        query = self.db_session.query(ReferredTransactionSettlement)
        search_text = (search_text or '').strip()

        if referral_id:
            query = query.filter(ReferredTransactionSettlement.created_for == referral_id)

        query = self._apply_date_filter(query, ReferredTransactionSettlement.created_at, start_date, last_date)

        if search_text:
            query = (
                query.join(ReferredTransactionSettlement.referral)
                .join(Person)
                .filter(
                    or_(
                        Person.first_name.ilike(f"%{search_text}%"),
                        Person.last_name.ilike(f"%{search_text}%"),
                        Person.middle_name.ilike(f"%{search_text}%"),
                        Person.phone.ilike(f"%{search_text}%")
                    )
                )
            )

        count = query.count()
        if skip:
            query = query.offset(skip)
        if limit:
            query = query.limit(limit)

        st = query.all()

        results = []
        for settlement in st:
            # base settlement fields
            dto = ReferredTransactionSettlementResponseDTO.from_orm(settlement).dict()

            # replace each transaction payload with the fully built version from get_by_id
            details = []
            for detail in settlement.settlement_detail:
                tx_full = self.get_by_id(detail.ref_transaction_id) if detail.ref_transaction_id else None
                details.append({
                    "id": detail.id,
                    "ref_transaction_id": detail.ref_transaction_id,
                    "transaction": tx_full
                })

            dto["settlement_detail"] = details
            results.append(dto)

        return {
            'data': results,
            'total': count
        }

    def create_settlement(self,
                          created_for: int,
                          commission: float,
                          created_by: int,
                          ref_transaction_ids: list[int]
                          ) -> ReferredTransactionSettlement:

        settlement = ReferredTransactionSettlement(
            created_for=created_for,
            commission=commission,
            created_by=created_by
        )

        self.db_session.add(settlement)
        self.db_session.flush()  # ensures settlement.id is generated

        details = []

        for tx_id in ref_transaction_ids:
            # create settlement detail
            detail = ReferredTransactionSettlementDetail(
                settlement_id=settlement.id,
                ref_transaction_id=tx_id
            )
            details.append(detail)

            # update referred transaction status
            ref = (
                self.db_session.query(ReferredTransaction)
                .filter(ReferredTransaction.transaction_id == tx_id)
                .first()
            )
            if ref:
                ref.status = ReferredTransactionStatus.Settled

        self.db_session.add_all(details)
        self.db_session.commit()
        self.db_session.refresh(settlement)

        return ReferredTransactionSettlementResponseDTO.from_orm(settlement)
