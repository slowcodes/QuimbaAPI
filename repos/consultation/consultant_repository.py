from datetime import date, datetime, timedelta
from typing import List, Optional

from sqlalchemy import and_, cast, DateTime, select
from sqlalchemy.orm import Session, selectinload

from dtos.consultant import BaseCaseDTO, ConsultationQueueDTO
from dtos.consultation import SymptomDTO, ClinicalExaminationDTO, PresentingSymptomDTO, ConsultantDTO, \
    InHoursDTO, SpecialismDTO, ConsultantCreateDTO
from dtos.services import PriceCodeDTO
from models.auth import BusinessUser
from models.consultation import Symptom, ClinicalExamination, PresentingSymptom, Specialist, Specialism, \
    SpecialistSpecialization, InHours, InHourFrequency, ConsultationQueue, InternalSystems, Consultations
from models.lab.lab import QueueStatus
from models.services.services import PriceCode, BusinessServices, StoreVisibility, ServiceType, ServiceBooking, \
    ServiceBookingDetail, BookingType
from models.transaction import Transaction
from repos.auth_repository import UserRepository
from repos.client.client_repository import ClientRepository
from repos.services.price_repository import PriceRepository
from repos.services.service_repository import ServiceRepository


class ConsultantRepository:
    def __init__(self, db: Session):
        self.db = db
        self.user_repository = UserRepository(db)
        self.service_repository = ServiceRepository(db)
        self.price_repository = PriceRepository(db)
        self.client_repository = ClientRepository(db)

        cols = [
            Transaction.transaction_time,
            Transaction.transaction_status,
            Specialist.id.label("specialist_id"),
            Transaction.id.label("transaction_id"),
            ConsultationQueue.id,
            ServiceBooking.client_id,
            ServiceBookingDetail.booking_id,
            ConsultationQueue.scheduled_at,
            ConsultationQueue.id.label("schedule_id"),
            ConsultationQueue.specialization_id.label("specialization_id"),
            ConsultationQueue.consultation_time,
            ConsultationQueue.notes,
            InHours.start_time,
            ConsultationQueue.status
        ]

        self.queue = self.db.query(*cols).select_from(ConsultationQueue) \
            .join(ServiceBookingDetail, ConsultationQueue.booking_id == ServiceBookingDetail.id) \
            .join(ServiceBooking, ServiceBooking.id == ServiceBookingDetail.booking_id) \
            .join(Transaction, Transaction.id == ServiceBooking.transaction_id) \
            .join(InHours, InHours.id == ConsultationQueue.schedule_id) \
            .join(Specialist, Specialist.id == InHours.specialist_id)

    def get_symptom(self) -> List[SymptomDTO]:
        symptoms = self.db.query(Symptom).all()
        return [SymptomDTO(symptom=symptom.symptom, id=symptom.id) for symptom in symptoms]

    def in_hours_dto(self, hours: InHours) -> InHoursDTO:
        return InHoursDTO(
            id=hours.id,
            start_time=hours.start_time.strftime("%Y-%m-%d %H:%M:%S"),
            end_time=hours.start_time.strftime("%Y-%m-%d %H:%M:%S"),
            specialist_id=hours.specialist_id,
            frequency=hours.frequency,
            business_service=self.service_repository.get_business_service_by_id(hours.service_id)
        )

    def addInHours(self, in_hours: InHoursDTO) -> InHoursDTO:
        price = self.price_repository.create(
            PriceCodeDTO(
                service_price=in_hours.business_service.pc.service_price,
                discount=in_hours.business_service.pc.discount
            )
        )

        # This is also a service. Therefore list as a service
        business_service = BusinessServices(
            price_code=price.id,
            ext_turn_around_time=in_hours.business_service.ext_turn_around_time,
            visibility=StoreVisibility.Active,
            service_type=ServiceType.Consultation
        )
        self.db.add(business_service)
        self.db.flush()

        hours = InHours(
            start_time=in_hours.start_time,
            end_time=in_hours.end_time,
            specialist_id=in_hours.specialist_id,
            frequency=in_hours.frequency,
            service_id=business_service.service_id
        )
        self.db.add(hours)
        self.db.commit()
        self.db.refresh(hours)
        return self.in_hours_dto(hours)

    def get_expanded_in_hours(self, start_date: str, end_date: str, consultant_id: int) -> List[InHoursDTO]:
        days = []
        current = datetime.strptime(start_date, "%Y-%m-%d %H:%M:%S")
        end = current + timedelta(days=6)

        if current > end:
            print("Error: start_time is after end_time. No schedule to expand.")
            return days

        while current <= end:
            in_hour_schedule = self.db.query(InHours).filter(
                and_(
                    InHours.start_time <= current,
                    InHours.end_time <= end
                ))

            if consultant_id:
                in_hour_schedule = in_hour_schedule.filter(InHours.specialist_id == consultant_id)

            in_hour_schedule = in_hour_schedule.all()
            for ih in in_hour_schedule:
                st_time = ih.start_time.time()
                ed_time = ih.end_time.time()
                weekday = current.weekday()
                add = False

                if ih.frequency == InHourFrequency.Daily:
                    add = True
                elif ih.frequency == InHourFrequency.Weekly:
                    add = current.weekday() == ih.start_time.weekday()
                elif ih.frequency == InHourFrequency.EveryDayOfTheWeek:
                    add = True
                elif ih.frequency == InHourFrequency.EveryWeekDay:
                    add = weekday < 5

                if add:
                    days.append({
                        'start_time': current.strftime("%Y-%m-%d") + " " + str(st_time),
                        'end_time': current.strftime("%Y-%m-%d") + " " + str(ed_time),
                        'schedule': InHoursDTO.from_orm(ih)
                    })

            current += timedelta(days=1)

        return days

    def get_branch_consulting_hours(
            self, branch_id: int, start_date: date, end_date: date
    ) -> List[dict]:
        schedules = (
            self.db.query(InHours)
            .join(Specialist)
            .filter(
                Specialist.user_id.in_(
                    select(BusinessUser.user_id).where(
                        BusinessUser.business_branch_id == branch_id
                    )
                ),
                InHours.start_time < datetime.combine(end_date + timedelta(days=1), datetime.min.time())
            )
            .all()
        )

        physicians = {}
        business_services = {}
        current_date = start_date
        while current_date <= end_date:
            for schedule in schedules:
                schedule_date = schedule.start_time.date()
                if current_date < schedule_date:
                    continue

                if schedule.frequency == InHourFrequency.Weekly:
                    occurs = current_date.weekday() == schedule_date.weekday()
                elif schedule.frequency in (
                        InHourFrequency.Daily,
                        InHourFrequency.EveryDayOfTheWeek
                ):
                    occurs = True
                elif schedule.frequency == InHourFrequency.EveryWeekDay:
                    occurs = current_date.weekday() < 5
                elif schedule.frequency == InHourFrequency.WeekendsOnly:
                    occurs = current_date.weekday() >= 5
                else:
                    occurs = False

                if occurs:
                    start_time = datetime.combine(current_date, schedule.start_time.time())
                    end_time = datetime.combine(current_date, schedule.end_time.time())
                    if schedule.service_id not in business_services:
                        business_service = self.service_repository.get_business_service_by_id(
                            schedule.service_id
                        )
                        business_services[schedule.service_id] = (
                            business_service.model_dump(mode="json")
                            if business_service is not None
                            else None
                        )
                    person = schedule.consultant.user.person
                    physician = physicians.setdefault(
                        schedule.specialist_id,
                        {
                            "physician_name": f"{person.first_name} {person.last_name}",
                            "specializations": [
                                {
                                    "id": item.specialism.id,
                                    "department": item.specialism.department,
                                    "specialist_title": item.specialism.specialist_title
                                }
                                for item in schedule.consultant.specializations
                                if item.specialism is not None
                            ],
                            "consulting_times": []
                        }
                    )
                    physician["consulting_times"].append({
                        "id": schedule.id,
                        "start_time": start_time.strftime("%Y-%m-%d %H:%M:%S"),
                        "end_time": end_time.strftime("%Y-%m-%d %H:%M:%S"),
                        "business_service": business_services[schedule.service_id]
                    })
            current_date += timedelta(days=1)

        return list(physicians.values())

    def add_consultant_queue(self, consultant_queue: ConsultationQueueDTO):
        try:
            obj = ConsultationQueue(
                schedule_id=consultant_queue.schedule_id,
                # scheduled_at=consultant_queue.scheduled_at,
                status=consultant_queue.status,
                booking_id=consultant_queue.booking_id,
                specialization_id=consultant_queue.specialization_id,
                notes=consultant_queue.notes,
                consultation_time=consultant_queue.consultation_time
            )
            self.db.add(obj)
            self.db.commit()
            self.db.refresh(obj)
            res = ConsultationQueueDTO(
                id=obj.id,
                schedule_id=obj.schedule_id,
                # scheduled_at=consultant_queue.scheduled_at.strftime("%Y-%m-%d"),
                # consultation_time=consultant_queue.consultation_time.strftime("%Y-%m-%d %H:%M:%S"),
                status=obj.status,
                booking_id=obj.booking_id,
                specialization_id=obj.specialization_id,
                notes=obj.notes
            )

            return res
        except Exception as e:
            self.db.rollback()
            print(f"Error adding consultant queue: {e}")

    def get_consultant_queue(
            self,
            consultant_id: int = 0,
            client_id: int = 0,
            start_date: Optional[str] = None,
            last_date: Optional[str] = None,
            in_hour_id: int = 0,
            status: Optional[str] = None,
            branch_id: Optional[int] = None
    ) -> List[ConsultationQueueDTO]:
        """
        Retrieve consultation queue entries filtered by consultant, branch, client, date range, schedule, and status.
        """

        # Base query
        query = self.db.query(ConsultationQueue).join(InHours).join(Specialist)

        # Filters
        filters = []

        if consultant_id:
            filters.append(InHours.specialist_id == consultant_id)

        if branch_id is not None:
            filters.append(
                Specialist.user_id.in_(
                    select(BusinessUser.user_id).where(
                        BusinessUser.business_branch_id == branch_id
                    )
                )
            )

        if client_id:
            # Assuming ConsultationQueue links to ServiceBookingDetail -> ServiceBooking -> Client
            query = query.join(ServiceBookingDetail).join(ServiceBooking)
            filters.append(ServiceBooking.client_id == client_id)

        if in_hour_id:
            filters.append(ConsultationQueue.schedule_id == in_hour_id)

        if status:
            try:
                status_enum = QueueStatus(status)
                filters.append(ConsultationQueue.status == status_enum)
            except ValueError:
                raise ValueError(f"Invalid status: {status}")

        # # Handle date range
        if start_date:
            try:
                start_dt = datetime.strptime(start_date, "%Y-%m-%d")
                filters.append(ConsultationQueue.consultation_time >= start_dt)
            except ValueError:
                raise ValueError("Invalid start_date format. Use YYYY-MM-DD.")

        if last_date:
            try:
                end_dt = datetime.strptime(last_date, "%Y-%m-%d")
                filters.append(ConsultationQueue.consultation_time < end_dt + timedelta(days=1))
            except ValueError:
                raise ValueError("Invalid last_date format. Use YYYY-MM-DD.")

        # # Apply filters
        if filters:
            query = query.filter(and_(*filters))

        # # Optional: eager load relationships
        query = query.options(
            selectinload(ConsultationQueue.schedule).selectinload(InHours.consultant),
            selectinload(ConsultationQueue.booking_detail)
        )

        # Execute and return
        results = query.order_by(ConsultationQueue.scheduled_at.desc()).all()
        return [ConsultationQueueDTO.from_orm(res) for res in results]

    def get_schedule_bookings_for_date(
            self, schedule_id: int, booking_date: date
    ) -> List[ConsultationQueueDTO]:
        day_start = datetime.combine(booking_date, datetime.min.time())
        day_end = day_start + timedelta(days=1)
        results = (
            self.db.query(ConsultationQueue)
            .filter(
                ConsultationQueue.schedule_id == schedule_id,
                ConsultationQueue.consultation_time >= day_start,
                ConsultationQueue.consultation_time < day_end,
            )
            .options(
                selectinload(ConsultationQueue.booking_detail)
                .selectinload(ServiceBookingDetail.booking)
                .selectinload(ServiceBooking.client)
            )
            .order_by(ConsultationQueue.consultation_time)
            .all()
        )
        return [ConsultationQueueDTO.from_orm(result) for result in results]

    def get_consultation_service_booking(self, transaction_id: int):
        cols = [
            ServiceBooking.id.label("booking_id"),
            ServiceBookingDetail.price_code,
            ServiceBookingDetail.id.label("booking_detail_id"),
            ServiceBookingDetail.service_id,
            ServiceBookingDetail.booking_type,
            InHours.specialist_id,
            Specialism.department,
            ServiceBooking.client_id,
            PriceCode.service_price,
            PriceCode.id.label("service_price_code"),
            BusinessServices.ext_turn_around_time,
            ServiceBooking.transaction_id,
        ]

        app_res = self.db.query(*cols).select_from(ServiceBookingDetail). \
            join(ServiceBooking, ServiceBooking.id == ServiceBookingDetail.booking_id). \
            join(PriceCode, PriceCode.id == ServiceBookingDetail.price_code). \
            join(ConsultationQueue, ConsultationQueue.booking_id == ServiceBookingDetail.id). \
            join(InHours, InHours.id == ConsultationQueue.schedule_id). \
            join(Specialism, Specialism.id == ConsultationQueue.specialization_id). \
            join(BusinessServices, BusinessServices.service_id == InHours.service_id). \
            filter(ServiceBookingDetail.booking_type == BookingType.Appointment)

        res = app_res.filter(ServiceBooking.transaction_id == transaction_id).all()

        cos = []
        for result in res:
            consultant = self.get_consultant(result.specialist_id)
            service_desc = result.department + " Consultation with " + consultant.user.person.first_name + " " + consultant.user.person.last_name
            cos.append({
                'booking_details_id': result.booking_detail_id,
                'service_id': result.service_id,
                'lab_service_name': service_desc,
                # 'lab_service_desc': result.lab_service_desc,
                'price_code': result.service_price_code,
                'price': result.service_price,
                'ext_turn_around_time': result.ext_turn_around_time
            })
        return cos

    def get_clinical_examination(db: Session, clinical_examination_id: int) -> ClinicalExaminationDTO:
        db_clinical_examination = db.query(ClinicalExamination).filter(
            ClinicalExamination.id == clinical_examination_id).first()
        return ClinicalExaminationDTO(**db_clinical_examination.__dict__) if db_clinical_examination else None

    def update_clinical_examination(db: Session, db_clinical_examination: ClinicalExamination,
                                    clinical_examination_data: ClinicalExaminationDTO) -> ClinicalExaminationDTO:
        for field, value in clinical_examination_data.dict().items():
            setattr(db_clinical_examination, field, value)
        db.commit()
        db.refresh(db_clinical_examination)
        return ClinicalExaminationDTO(**db_clinical_examination.__dict__)

    def create_presenting_symptom(db: Session, presenting_symptom_data: PresentingSymptomDTO) -> PresentingSymptomDTO:
        db_presenting_symptom = PresentingSymptom(**presenting_symptom_data.dict())
        db.add(db_presenting_symptom)
        db.commit()
        db.refresh(db_presenting_symptom)
        return PresentingSymptomDTO(**db_presenting_symptom.__dict__)

    def get_presenting_symptom(db: Session, presenting_symptom_id: int) -> PresentingSymptomDTO:
        db_presenting_symptom = db.query(PresentingSymptom).filter(
            PresentingSymptom.id == presenting_symptom_id).first()
        return PresentingSymptomDTO(**db_presenting_symptom.__dict__) if db_presenting_symptom else None

    def update_presenting_symptom(db: Session, db_presenting_symptom: PresentingSymptom,
                                  presenting_symptom_data: PresentingSymptomDTO) -> PresentingSymptomDTO:
        for field, value in presenting_symptom_data.dict().items():
            setattr(db_presenting_symptom, field, value)
        db.commit()
        db.refresh(db_presenting_symptom)
        return PresentingSymptomDTO(**db_presenting_symptom.__dict__)

    # PresentingSymptom Repository
    def create_presenting_symptom(db: Session, presenting_symptom: PresentingSymptomDTO) -> ClinicalExaminationDTO:
        db_presenting_symptom = PresentingSymptom(**presenting_symptom.dict())
        db.add(db_presenting_symptom)
        db.commit()
        db.refresh(db_presenting_symptom)
        return {
            'id': db_presenting_symptom.id,
            'severity': db_presenting_symptom.severity,
            'frequency': db_presenting_symptom.frequency,
            'symptom_id': db_presenting_symptom.symptom_id,
            'clinical_examination_id': db_presenting_symptom.clinical_examination_id
        }

    # ClinicalExamination Repository
    def create_clinical_examination(self, clinical_examination: ClinicalExaminationDTO) -> ClinicalExaminationDTO:
        # db_clinical_examination = ClinicalExamination(**clinical_examination.dict())
        db_clinical_examination = ClinicalExamination(
            presenting_complaints=clinical_examination.presenting_complaints,
            transaction_id=clinical_examination.transaction_id,
            conducted_by=1
        )
        self.db.add(db_clinical_examination)
        self.db.commit()
        self.db.refresh(db_clinical_examination)

        sym: List[PresentingSymptomDTO] = []
        for symp in clinical_examination.symptoms:
            sym.append(
                self.create_presenting_symptom(
                    PresentingSymptomDTO(
                        symptom_id=symp.symptom_id,
                        clinical_examination_id=db_clinical_examination.id,
                        severity=symp.severity,
                        frequency=symp.frequency
                    )
                )
            )

        return {
            'id': db_clinical_examination.id,
            'transaction_id': db_clinical_examination.transaction_id,
            'conducted_by': db_clinical_examination.conducted_by,
            'symptoms': sym,
            'conducted_at': db_clinical_examination.conducted_at,
            'presenting_complaints': db_clinical_examination.presenting_complaints
        }

    def get_clinical_examination(self, clinical_examination_id: int) -> Optional[ClinicalExamination]:
        return self.db.query(ClinicalExamination).filter(ClinicalExamination.id == clinical_examination_id).first()

    def update_clinical_examination(self, clinical_examination_id: int,
                                    clinical_examination: ClinicalExaminationDTO) -> Optional[ClinicalExaminationDTO]:
        db_clinical_examination = self.db.query(ClinicalExamination).filter(
            ClinicalExamination.id == clinical_examination_id).first()
        if db_clinical_examination:
            update_data = clinical_examination.dict(exclude_unset=True)
            for key, value in update_data.items():
                setattr(db_clinical_examination, key, value)
            self.db.commit()
            self.db.refresh(db_clinical_examination)
        return db_clinical_examination

    def delete_clinical_examination(self, clinical_examination_id: int) -> Optional[ClinicalExaminationDTO]:
        db_clinical_examination = self.db.query(ClinicalExamination).filter(
            ClinicalExamination.id == clinical_examination_id).first()
        if db_clinical_examination:
            self.db.delete(db_clinical_examination)
            self.db.commit()
        return db_clinical_examination

    def get_consultant_by_user_id(self, user_id: int):
        return self.db.query(Specialist).filter(Specialist.user_id == user_id).first()

    def get_consultant_by_id(self, consultant_id: int):
        return self.db.query(Specialist).filter(Specialist.id == consultant_id).first()

    def get_specializations(self, limit: int = 100, skip: int = 0):
        return self.db.query(Specialism).limit(limit).offset(skip).all()

    def add_consultant_specialization(self, consultant_id: int, specialization_id):
        consultant = self.get_consultant_by_id(consultant_id)
        if consultant:
            spec = SpecialistSpecialization(specialist_id=consultant.id, specialism_id=specialization_id)
            self.db.add(spec)
            self.db.commit()
            self.db.refresh(spec)
            return spec
        return None

    def add_consultant(self, consultant_dto: ConsultantCreateDTO):
        consultant = Specialist(
            user_id=consultant_dto.user_id,
            title=consultant_dto.title
        )

        try:
            self.db.add(consultant)
            self.db.commit()
            self.db.refresh(consultant)

            for specialization in consultant_dto.specializations:
                self.add_consultant_specialization(consultant.id, specialization)

            return ConsultantDTO.from_orm(consultant)
        except Exception as e:
            self.db.rollback()
            raise e

    def update_consultant(self, consultant_id: int, consultant_dto: ConsultantDTO):
        consultant = self.get_consultant_by_id(consultant_id)
        if consultant:
            consultant.title = consultant_dto.title
            self.db.commit()
            self.db.refresh(consultant)

            # Update specializations
            existing_specializations = self.db.query(SpecialistSpecialization).filter(
                SpecialistSpecialization.specialist_id == consultant.id).all()
            existing_spec_ids = {spec.specialism_id for spec in existing_specializations}
            new_spec_ids = {spec for spec in consultant_dto.specializations}

            # Add new specializations
            for spec_id in new_spec_ids - existing_spec_ids:
                self.add_consultant_specialization(consultant.id, spec_id)

            # Remove old specializations
            for spec in existing_specializations:
                if spec.specialism_id not in new_spec_ids:
                    self.db.delete(spec)
            self.db.commit()

            return ConsultantDTO.from_orm(consultant)
        return None

    def get_consultants(
        self, skip: int = 0, limit: int = 100, branch_id: Optional[int] = None
    ) -> List[ConsultantDTO]:
        query = self.db.query(Specialist)
        if branch_id is not None:
            query = query.filter(
                Specialist.user_id.in_(
                    select(BusinessUser.user_id).where(
                        BusinessUser.business_branch_id == branch_id
                    )
                )
            )
        query = query.offset(skip).limit(limit).all()
        return [ConsultantDTO.from_orm(consultant) for consultant in query]

    def get_consultation_queue_by_id(self, queue_id: int):
        qu = self.queue.filter(ConsultationQueue.id == queue_id).first()
        booking_details = self.get_consultation_service_booking(qu.transaction_id)[0]
        client = self.client_repository.get_client(qu.client_id)
        return ConsultationQueueDTO(
            id=qu.id,
            schedule_id=qu.schedule_id,
            scheduled_at=qu.scheduled_at.strftime("%Y-%m-%d %H:%M:%S"),
            consultation_time=qu.consultation_time.strftime("%Y-%m-%d %H:%M:%S"),
            status=qu.status,
            booking_detail=booking_details,
            client=client,
            booking_id=qu.booking_id,
            specialization_id=qu.specialization_id,
            notes=qu.notes,
            base_cases=self.get_base_cases_by_client_id(client["id"])
        )

    def get_base_cases_by_client_id(self, client_id: int) -> List[BaseCaseDTO]:
        base_cases = []
        cols = [
            Consultations.id,
            Consultations.reason_for_visit,
            Consultations.preliminary_diagnosis,
            Consultations.created_at,
            Consultations.case_status
        ]
        queue = self.db.query(*cols).select_from(Consultations) \
            .join(ConsultationQueue, ConsultationQueue.id == Consultations.queue_id) \
            .join(ServiceBookingDetail, ConsultationQueue.booking_id == ServiceBookingDetail.id) \
            .join(ServiceBooking, ServiceBooking.id == ServiceBookingDetail.booking_id) \
            .filter(ServiceBooking.client_id == client_id).all()

        for q in queue:
            base_cases.append(
                BaseCaseDTO(
                    consultation_id=q.id,
                    presenting_complaint=q.reason_for_visit,
                    preliminary_diagnosis=q.preliminary_diagnosis,
                    date_of_visit=q.created_at,
                    case_status=q.case_status
                )
            )
        return base_cases

    def get_consultant(self, consultant_id: int):
        consultant = self.db.query(Specialist).filter(Specialist.id == consultant_id).one_or_none()

        if consultant:
            return ConsultantDTO.from_orm(consultant)
            # specializations = self.db.query(Specialism) \
            #     .join(SpecialistSpecialization, Specialism.id == SpecialistSpecialization.specialism_id) \
            #     .filter(SpecialistSpecialization.specialist_id == consultant_id).all()
            # return ConsultantDTO(
            #     id=consultant.id,
            #     user=self.user_repository.get_usr_by_id(consultant.user_id),
            #     title=consultant.title,
            #     specializations=[
            #         SpecialismDTO(id=spec.id, department=spec.department, specialist_title=spec.specialist_title)
            #         for spec in specializations]
            # )

    def get_internal_systems(self) -> List[str]:
        # get enum internal systems
        return [e.value for e in InternalSystems]
