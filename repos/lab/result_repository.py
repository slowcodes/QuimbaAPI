import logging
import traceback
from collections import defaultdict
from datetime import datetime
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from dtos.auth import UserDTO
from dtos.lab import SampleResultDTO, VerifiedResultEntryDTO, DateFilterDTO, LabResultLogCreate
from models.client import Person, Client
from models.lab.lab import DynamicParameter, ExperimentParameter, ExperimentResultReading, SampleResult, \
    LabVerifiedResult, QueueStatus, ResultStatus, LabResultLog, CollectedSamples, LabServicesQueue, LabService, \
    Laboratory, LabType
from models.services.services import ServiceBooking, BookingStatus, ServiceBookingDetail, BusinessServices
from models.transaction import Transaction
from repos.auth_repository import UserRepository
from repos.lab.experiment_repository import ExperimentRepository
from repos.lab.result.approved_lab_booking_result import ApprovedLabBookingResultRepository
from repos.lab.result.lab_result_log_repository import LabResultLogRepository
from repos.lab.sample_repository import CollectedSamplesRepository
from repos.services.service_repository import ServiceRepository
from repos.transaction_repository import TransactionRepository
from messaging.mailgun import send_lab_result_ready_email

logger = logging.getLogger(__name__)


class ResultRepository:
    def __init__(self, db_session: Session):
        self.db_session = db_session
        self.service_repository = ServiceRepository(self.db_session)
        self.collected_sample_repository = CollectedSamplesRepository(self.db_session)
        self.transaction_repository = TransactionRepository(self.db_session)

    def create_result(self, sample_result: SampleResultDTO) -> SampleResultDTO:
        if self.sample_result_exist(sample_result):
            raise ValueError("Sample result already exists for this queue")

        result = SampleResult(queue_id=sample_result.queue_id,
                              created_by=sample_result.created_by,
                              comment=sample_result.comment)
        self.db_session.add(result)

        # update collected sample as processed
        self.collected_sample_repository.update_processed_sample(
            result.queue_id
        )

        # get queue and update status
        queue = self.db_session.query(LabServicesQueue).filter(LabServicesQueue.id == result.queue_id).first()
        if queue:
            queue.status = QueueStatus.Processed

        self.db_session.commit()
        return SampleResultDTO.from_orm(result)

    def delete_result(self, sample_result_id: int) -> bool:
        try:
            result = self.get_result_by_id(sample_result_id)

            if result is not None:

                # delete experiment reading
                errr = ExperimentRepository(self.db_session)
                errr.delete_experiment_reading_result_id(result.id)

                # delete verification if it exists
                self.db_session.query(LabVerifiedResult).filter(LabVerifiedResult.result_id == result.id).delete()

                if result.queue.lab_service.lab_type == LabType.Observation:
                    # set queue as processing
                    lab_service_queue = self.db_session.query(LabServicesQueue).filter(
                        LabServicesQueue.id == result.queue_id).first()
                    if lab_service_queue:
                        lab_service_queue.status = QueueStatus.Processing
                else:
                    # update sample status to processing
                    csr = CollectedSamplesRepository(self.db_session)
                    csr.update_processed_sample(result.queue_id, QueueStatus.Processing)

                sample_result = self.db_session.query(SampleResult).filter(SampleResult.id == sample_result_id).first()
                self.db_session.delete(sample_result)
                self.db_session.commit()
                return True

            else:
                return False

        except Exception as e:
            self.db_session.rollback()
            traceback.print_exc()  # ✅ FULL STACK TRACE
            raise  #

    def sample_result_exist(self, sample_result: SampleResultDTO) -> bool:
        exist = self.db_session.query(SampleResult).filter(SampleResult.queue_id == sample_result.queue_id).first()

        if exist:
            return True

        return False

    def get_result_by_id(self, result_id: int) -> SampleResultDTO:
        res = self.db_session.query(SampleResult).filter(SampleResult.id == result_id).first()

        if res:
            return SampleResultDTO.from_orm(res)
        return None

    def get_all_sample_results(self, limit: int, skip: int, lab_id=0, search_keyword: str = '',
                               dateFilter: DateFilterDTO = None, client_id: int = 0,
                               branch_id: Optional[int] = None) -> dict:

        base_query = self.db_session.query(SampleResult).options(
            joinedload(SampleResult.queue)
            .joinedload(LabServicesQueue.dynamic_parameters)
            .joinedload(DynamicParameter.lab_experiment),
            joinedload(SampleResult.experiment_readings)
            .joinedload(ExperimentResultReading.parameter)
            .joinedload(ExperimentParameter.lab_experiment),
        )
        status_value = None
        start_date = None
        last_date = None
        if dateFilter:
            status_value = getattr(dateFilter, "status", None)
            start_date = getattr(dateFilter, "start_date", None)
            last_date = getattr(dateFilter, "last_date", None)
            if isinstance(dateFilter, dict):
                status_value = dateFilter.get("status")
                start_date = dateFilter.get("start_date")
                last_date = dateFilter.get("last_date")
        status_filter = None
        status_member = None
        if status_value:
            if isinstance(status_value, ResultStatus):
                normalized_status = status_value.value.lower()
            else:
                normalized_status = str(status_value).strip().lower()
            if normalized_status in {"not verified", "not_verified", "not-verified", "unverified"}:
                status_filter = "not_verified"
            else:
                for member in ResultStatus:
                    if normalized_status in {member.name.lower(), member.value.lower()}:
                        status_member = member
                        break
                if status_member is not None:
                    status_filter = "verified_status"

        def apply_sample_result_filters(query, include_status_filter: bool):
            local_joined_queue = False
            local_joined_lab_service = False

            if lab_id != 0 or branch_id is not None:
                query = query.join(LabServicesQueue, LabServicesQueue.id == SampleResult.queue_id) \
                    .join(LabService, LabService.id == LabServicesQueue.lab_service_id)
                local_joined_queue = True
                local_joined_lab_service = True

                if lab_id != 0:
                    query = query.filter(LabService.lab_id == lab_id)
                if branch_id is not None:
                    query = query.join(Laboratory, Laboratory.id == LabService.lab_id) \
                        .filter(Laboratory.branch_id == branch_id)

            if include_status_filter:
                if status_filter == "not_verified":
                    query = query.outerjoin(
                        LabVerifiedResult, LabVerifiedResult.result_id == SampleResult.id
                    ).filter(LabVerifiedResult.id.is_(None))
                elif status_filter == "verified_status":
                    query = query.join(
                        LabVerifiedResult, LabVerifiedResult.result_id == SampleResult.id
                    ).filter(LabVerifiedResult.status == status_member)

            if search_keyword or client_id:
                if not local_joined_queue:
                    query = query.join(LabServicesQueue, LabServicesQueue.id == SampleResult.queue_id)
                    local_joined_queue = True
                if not local_joined_lab_service:
                    query = query.join(LabService, LabService.id == LabServicesQueue.lab_service_id)
                    local_joined_lab_service = True
                query = query.join(ServiceBookingDetail, ServiceBookingDetail.id == LabServicesQueue.booking_id) \
                    .join(ServiceBooking, ServiceBooking.id == ServiceBookingDetail.booking_id) \
                    .join(Client, Client.id == ServiceBooking.client_id)

                if client_id:
                    query = query.filter(ServiceBooking.client_id == client_id)

                if search_keyword:
                    query = query.join(Person, Person.id == Client.person_id) \
                        .filter(Person.first_name.ilike(f'%{search_keyword}%') |
                                Person.last_name.ilike(f'%{search_keyword}%') |
                                LabService.lab_service_name.ilike(f'%{search_keyword}%'))

            if start_date:
                query = query.filter(SampleResult.created_at >= start_date)
            if last_date:
                query = query.filter(SampleResult.created_at <= last_date)

            return query

        base_query = apply_sample_result_filters(base_query, include_status_filter=True)
        total_query = apply_sample_result_filters(
            self.db_session.query(SampleResult.id),
            include_status_filter=True,
        )
        total = total_query.with_entities(func.count(func.distinct(SampleResult.id))).scalar()
        if status_filter == "not_verified":
            total_verified = 0
        elif status_filter == "verified_status":
            total_verified = total
        else:
            total_verified_query = apply_sample_result_filters(
                self.db_session.query(SampleResult.id),
                include_status_filter=False,
            ).join(LabVerifiedResult, LabVerifiedResult.result_id == SampleResult.id)
            total_verified = total_verified_query.with_entities(
                func.count(func.distinct(SampleResult.id))
            ).scalar()
        res = base_query.order_by(SampleResult.id.desc()).limit(limit).offset(skip).all()

        return {
            'data': [SampleResultDTO.from_orm(record) for record in res],
            'total': total,
            'total_verified': total_verified,
            # 'total_not_verified': base_query.outerjoin(LabVerifiedResult, LabVerifiedResult.result
        }

    def compute_avg_processing_time(self, lab_service_id: int = 0, lab_id: int = 0, date_filter: DateFilterDTO = None):
        cols = [
            ServiceBookingDetail.booking_id,
            LabServicesQueue.scheduled_at.label("booking_time"),
            CollectedSamples.collected_at,
            ServiceBooking.transaction_id,
            BusinessServices.ext_turn_around_time,
            SampleResult.created_at.label("result_processed_at"),
            LabVerifiedResult.verified_at,
            LabService.lab_service_name
        ]

        rs = self.db_session.query(*cols).select_from(LabServicesQueue) \
            .join(LabService, LabService.id == LabServicesQueue.lab_service_id) \
            .join(BusinessServices, BusinessServices.service_id == LabService.service_id) \
            .join(CollectedSamples, CollectedSamples.queue_id == LabServicesQueue.id) \
            .join(SampleResult, SampleResult.sample_id == CollectedSamples.id) \
            .join(LabVerifiedResult, LabVerifiedResult.result_id == SampleResult.id) \
            .join(ServiceBookingDetail, ServiceBookingDetail.id == LabServicesQueue.booking_id) \
            .join(ServiceBooking, ServiceBooking.id == ServiceBookingDetail.booking_id) \

        if lab_id != 0:
            rs = rs.filter(LabService.lab_id == lab_id)

        elif lab_service_id != 0:
            rs = rs.filter(LabService.id == lab_service_id)

        if date_filter:
            start_date = date_filter['start_date']
            last_date = date_filter['last_date']
            status = date_filter['status']

            if start_date:
                rs = rs.filter(LabServicesQueue.scheduled_at >= start_date)
            if last_date:
                rs = rs.filter(LabServicesQueue.scheduled_at <= last_date)

        # ddd approval time
        rs = rs.all()

        total_booking_to_verification = 0
        total_booking_to_collection = 0
        total_booking_to_processing = 0
        count = len(rs)

        if count == 0:
            est_turn_around_time = 0
        else:
            est_turn_around_time = rs[0].ext_turn_around_time

        bookings_completed_before_est_delivery = 0
        bookings_completed_after_est_delivery = 0

        data = []
        for record in rs:
            data.append(
                {
                    'transaction_id': record.transaction_id,
                    'booking_id': record.booking_id,
                    'booking_time': record.booking_time,
                    'collected_at': record.collected_at,
                    'result_processed_at': record.result_processed_at,
                    'verified_at': record.verified_at,
                    'lab_service_name': record.lab_service_name
                }
            )
            booking_time = record.booking_time
            collected_at = record.collected_at
            result_processed_at = record.result_processed_at
            verified_at = record.verified_at

            booking_to_verification = (verified_at - booking_time).total_seconds()
            booking_to_collection = (collected_at - booking_time).total_seconds()
            booking_to_processing = (result_processed_at - booking_time).total_seconds()

            total_booking_to_verification += booking_to_verification
            total_booking_to_collection += booking_to_collection
            total_booking_to_processing += booking_to_processing

            if booking_to_verification <= est_turn_around_time * 60:
                bookings_completed_before_est_delivery += 1
            else:
                bookings_completed_after_est_delivery += 1

        avg_booking_to_verification = (total_booking_to_verification / count / 60) if count else 0
        avg_booking_to_collection = (total_booking_to_collection / count / 60) if count else 0
        avg_booking_to_processing = (total_booking_to_processing / count / 60) if count else 0

        return {
            'data': data,
            'total_number_of_bookings': count,
            'est_turn_around_time': est_turn_around_time,
            'booking_completed_before_est_delivery': bookings_completed_before_est_delivery,
            'booking_completed_after_est_delivery': bookings_completed_after_est_delivery,
            'avg_booking_to_verification': avg_booking_to_verification,
            'avg_booking_to_collection': avg_booking_to_collection,
            'avg_booking_to_processing': avg_booking_to_processing,
            'computed_est_turn_around_time': avg_booking_to_processing + avg_booking_to_collection + avg_booking_to_verification,
        }

    def generate_barchart_data(self, start_date: str,
                               last_date: str, interval: str, lab_id=0, lab_service_id=0):

        if interval not in ['daily', 'weekly', 'monthly']:
            raise ValueError("Interval must be 'daily', 'weekly', or 'monthly'")

        date_format = {
            'daily': '%Y-%m-%d',
            'weekly': '%Y-%W',
            'monthly': '%Y-%m'
        }[interval]

        # Determine the database dialect (SQLite, PostgreSQL, MySQL, etc.)
        dialect = str(self.db_session.bind.dialect)

        # Adjust date formatting function based on database dialect
        if 'sqlite' in dialect:
            date_func = func.strftime(date_format, Transaction.transaction_time)
        elif 'postgresql' in dialect:
            date_func = func.to_char
        else:
            # Default to MySQL's date_format function
            date_func = func.date_format

        rs = self.db_session.query(
            LabService.lab_service_name,
            date_func.label('period'),
            func.count(ServiceBooking.id).label('count')
        ).join(ServiceBookingDetail, ServiceBookingDetail.service_id == LabService.service_id) \
            .join(ServiceBooking, ServiceBooking.id == ServiceBookingDetail.booking_id) \
            .join(Transaction, Transaction.id == ServiceBooking.transaction_id)

        if lab_id != 0:
            rs = rs.filter(LabService.lab_id == lab_id)

        if lab_service_id != 0:
            rs = rs.filter(LabService.id == lab_service_id)

        if (start_date is not None) and (last_date is not None):
            start_date_dt = datetime.strptime(start_date, '%Y-%m-%d')
            end_date_dt = datetime.strptime(last_date, '%Y-%m-%d')
            rs = rs.filter(Transaction.transaction_time.between(start_date_dt, end_date_dt)) \
                .group_by('period', LabService.lab_service_name) \
                .order_by('period').all()
        else:
            rs = rs.group_by('period', LabService.lab_service_name) \
                .order_by('period').all()

        data = defaultdict(lambda: defaultdict(int))
        for record in rs:
            data[record.lab_service_name][record.period] = record.count

        return data

    def get_total_bookings_per_lab_service(self):
        rs = self.db_session.query(
            LabService.lab_service_name,
            func.count(ServiceBooking.id).label('total_bookings')
        ).join(ServiceBookingDetail, ServiceBookingDetail.service_id == LabService.service_id) \
            .join(ServiceBooking, ServiceBooking.id == ServiceBookingDetail.booking_id) \
            .group_by(LabService.lab_service_name) \
            .all()

        return {record.lab_service_name: record.total_bookings for record in rs}

    def get_collated_result_by_queue(
            self, limit, skip, lab_id, search_text: str, client_id: int,
            date_filter: DateFilterDTO, branch_id: Optional[int] = None
    ):

        trx = self.transaction_repository.get_all_lab(
            client_id=client_id,
            lab_id=lab_id,
            date_filter=date_filter,
            limit=limit,
            skip=skip,
            booking_status=date_filter["status"] if date_filter and "status" in date_filter else None,
            search_text=search_text,
            laboratory_branch_id=branch_id,
        )
        return trx

    def get_collated_result(self, limit, skip, lab_id,
                            booking_status: BookingStatus, search_text: str,
                            client_id: int, date_filter: DateFilterDTO, booking_id: int = 0):

        print("Fetching collated results with parameters:", booking_status)
        trp = TransactionRepository(self.db_session)
        rs = trp.get_all_lab(
            date_filter=date_filter,
            skip=skip,
            limit=limit,
            lab_id=lab_id,
            client_id=client_id,
            booking_status=booking_status
        )
        response = []
        for lab_booking in rs['transactions']:
            # get queue elements
            queue_elements = self.queue_repository.get_lab_service_queue_by_booking_id(lab_booking.booking_id)

            response.append(
                {
                    'transaction_id': lab_booking.id,
                    'transaction_time': lab_booking.transaction_time,
                    'status': lab_booking.booking_status,
                    'client_first_name': lab_booking.first_name,
                    'client_last_name': lab_booking.last_name,
                    'booking_id': lab_booking.booking_id,
                    'booking_completion_status': self.service_repository.get_booking_completion_status(
                        lab_booking.booking_id),
                    'queue': queue_elements,
                    'approval': ApprovedLabBookingResultRepository(self.db_session).get_by_booking_id(
                        lab_booking.booking_id),
                    'archived_log': LabResultLogRepository(self.db_session).get_by_booking_id(lab_booking.booking_id,
                                                                                              ResultStatus.Archived)

                }
            )

        return {
            'data': response,
            'total': rs['total']
        }

    def get_result_by_booking_id(self, booking_id: int):
        res = self.db_session.query(SampleResult) \
            .join(LabServicesQueue, LabServicesQueue.id == SampleResult.queue_id) \
            .join(ServiceBookingDetail, ServiceBookingDetail.id == LabServicesQueue.booking_id) \
            .join(ServiceBooking, ServiceBooking.id == ServiceBookingDetail.booking_id) \
            .filter(ServiceBooking.id == booking_id).all()

        return [SampleResultDTO.from_orm(record) for record in res]

    def _notify_client_result_ready(self, booking_detail_id: int) -> None:
        try:
            result = (
                self.db_session.query(
                    Person.email,
                    Person.first_name,
                    Person.last_name,
                    ServiceBooking.id.label("booking_id"),
                )
                .select_from(ServiceBookingDetail)
                .join(ServiceBooking, ServiceBooking.id == ServiceBookingDetail.booking_id)
                .join(Client, Client.id == ServiceBooking.client_id)
                .join(Person, Person.id == Client.person_id)
                .filter(ServiceBookingDetail.id == booking_detail_id)
                .one_or_none()
            )
        except Exception:
            logger.exception("Failed to load client details for booking detail %s", booking_detail_id)
            return

        if not result or not result.email:
            return

        client_name = " ".join(part for part in [result.first_name, result.last_name] if part).strip()
        try:
            send_lab_result_ready_email(result.email, client_name, result.booking_id)
        except Exception:
            logger.exception("Failed to send lab result ready email for booking %s", result.booking_id)

    def verify_result(self, verified_result_entry: VerifiedResultEntryDTO,
                      loggedInUser: UserDTO) -> VerifiedResultEntryDTO:
        verified = LabVerifiedResult(
            result_id=verified_result_entry.result_id,
            verified_by=loggedInUser.id,
            comment=verified_result_entry.comment,
            status=verified_result_entry.status
        )
        self.db_session.add(verified)
        self.db_session.commit()
        self.db_session.refresh(verified)

        # get all other results associated to this booking ID
        res = self.get_result_by_id(verified_result_entry.result_id)
        other_booking_results = self.get_result_by_booking_id(res.queue.booking_id)

        all_verified: bool = True
        for fellow_result in other_booking_results:
            if fellow_result.verification is None:
                all_verified = False

        if all_verified:
            # update booking status to All  Verified
            self.service_repository.update_booking_status(res.queue.booking_id, BookingStatus.Verified)
            self._notify_client_result_ready(res.queue.booking_id)

        return verified

    def archive_result(self, booking_id: int, user: UserDTO):
        LabResultLogRepository(self.db_session).create(LabResultLogCreate(
            booking_id=booking_id,
            logged_by=user.id,
            action=ResultStatus.Archived)
        )
        return self.service_repository.update_booking_status(booking_id,
                                                             BookingStatus.Processed)

    def unarchive_result(self, booking_id: int):
        LabResultLogRepository(self.db_session).delete_by_booking_id(booking_id, ResultStatus.Archived)
        return self.service_repository.update_booking_status(booking_id,
                                                             BookingStatus.Processing)

    def log_booking_result(self, booking_id: int, status: ResultStatus) -> LabResultLog:
        user = UserRepository(self.db_session)
        lab_result_log = LabResultLog(
            logged_by=user.get_logged_in_user_id(),
            booking_id=booking_id,
            action=status
        )
        self.db_session.add(lab_result_log)
        self.db_session.commit()
        self.db_session.refresh(lab_result_log)
        return lab_result_log
