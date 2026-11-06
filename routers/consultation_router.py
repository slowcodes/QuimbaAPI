import json
from datetime import date, timedelta
from typing import Annotated, Optional

from fastapi import APIRouter, HTTPException, Depends, Query
from fastapi.encoders import jsonable_encoder
from starlette import status
from starlette.responses import JSONResponse

from cache.redis import get_redis_client
from dtos.auth import UserDTO
from dtos.client.icd10 import Icd10Response
from dtos.consultant import ConsultationQueueDTO, ConsultationDetailDTO, ConsultationDTO, \
    ConsultationUpdate
from dtos.consultation import *
from sqlalchemy.orm import Session
from db import get_db
from models.lab.lab import QueueStatus
from repos.client.icd10_repository import Icd10Repository
from repos.consultation.clinical_examination_repository import ClinicalExaminationRepository
from repos.consultation.consultant_repository import ConsultantRepository
from repos.consultation.consultation_repository import ConsultationsRepository
from security.dependencies import require_access_privilege, get_current_active_user

consultation_router = APIRouter(prefix="/api/clinicals", tags=["Clinicals"])


def get_consultant_repository(db: Session = Depends(get_db)) -> ConsultantRepository:
    return ConsultantRepository(db)


def get_consultation_repository(db: Session = Depends(get_db)) -> ConsultationsRepository:
    return ConsultationsRepository(db)

def get_icd10_repository(db: Session = Depends(get_db)) -> Icd10Repository:
    return Icd10Repository(db)


@consultation_router.get("/symptoms", response_model=List[SymptomDTO], tags=["Symptoms"])
def read_symptoms(repo: ConsultantRepository = Depends(get_consultant_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    symptoms = repo.get_symptom()
    return symptoms


@consultation_router.get("/consultation/specializations", tags=["Symptoms"])
def read_specializations(skip: int = 0, limit: int = 100,
                         repo: ConsultantRepository = Depends(get_consultant_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    symptoms = repo.get_specializations(skip=skip, limit=limit)
    return symptoms


@consultation_router.post("/consultation/consultants", response_model=ConsultantDTO, tags=["Consultants"])
def add_consultant(consultant: ConsultantCreateDTO, repo: ConsultantRepository = Depends(get_consultant_repository),*,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    """
    Add a new consultant to the system.
    """
    return repo.add_consultant(consultant)


@consultation_router.put("/consultation/consultants", response_model=ConsultantDTO, tags=["Consultants"])
def update_consultant(consultant: ConsultantCreateDTO, repo: ConsultantRepository = Depends(get_consultant_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    """
    Update a consultant in the system.
    """
    updated_consultant = repo.update_consultant(consultant.id, consultant)
    if updated_consultant is None:
        raise HTTPException(status_code=404, detail="Consultant not found")
    return updated_consultant


@consultation_router.get("/consultation/consultants", response_model=List[ConsultantDTO], tags=["Consultants"])
def get_consultants(branch_id: int = Query(...), skip: int = 0, limit: int = 100,
                    repo: ConsultantRepository = Depends(get_consultant_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    """
    Get a list of consultants with optional pagination.
    """
    return repo.get_consultants(skip=skip, limit=limit, branch_id=branch_id)


@consultation_router.get("/consultation/consultant/", response_model=ConsultantDTO | None, tags=["Consultants"])
def get_consultant(
        current_user: Annotated[UserDTO, Depends(get_current_active_user)],
        repo: ConsultantRepository = Depends(get_consultant_repository),
        id: int = 0):
    """
    Get a consultant.
    """
    return repo.get_consultant(id) if id != 0 else repo.get_consultant_by_user_id(current_user.id)


@consultation_router.get("/consultation/consultant/by-user/{user_id}", response_model=ConsultantDTO, tags=["Consultants"])
def get_consultant_by_user_id(
        user_id: int,
        repo: ConsultantRepository = Depends(get_consultant_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    """
    Get a consultant by user id.
    """
    consultant = repo.get_consultant_by_user_id(user_id)
    if consultant is None:
        raise HTTPException(status_code=404, detail="Consultant not found")
    return consultant


@consultation_router.post("/consultation/consultants/inhours", response_model=InHoursDTO)
def add_consulting_hours(in_hours: InHoursDTO,
                         repo: ConsultantRepository = Depends(get_consultant_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    """
    Add a new consulting hours.
    """
    return repo.addInHours(in_hours)


@consultation_router.get("/consultation/consultants/inhours")
def get_all_consulting_hours(start_time: str, end_time: str,
                             current_user: Annotated[UserDTO, Depends(get_current_active_user)],
                             repo: ConsultantRepository = Depends(get_consultant_repository),
                             consultant_id: int = 0,
                             ):
    if consultant_id == 0:  # Get consultations of current use
        consultant = repo.get_consultant_by_user_id(current_user.id)
        return repo.get_expanded_in_hours(start_time, end_time, consultant.id)

    return repo.get_expanded_in_hours(start_time, end_time, consultant_id)


@consultation_router.get("/consultation/consultants/inhours/branch")
def get_branch_consulting_hours(
        current_user: Annotated[UserDTO, Depends(get_current_active_user)],
        branch_id: int = Query(...),
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        repo: ConsultantRepository = Depends(get_consultant_repository)
):
    if (start_date is None) != (end_date is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Both start_date and end_date must be provided together"
        )

    if start_date is None:
        today = date.today()
        start_date = today - timedelta(days=today.weekday())
        end_date = start_date + timedelta(days=6)
    elif start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="start_date must be on or before end_date"
        )

    return repo.get_branch_consulting_hours(branch_id, start_date, end_date)


@consultation_router.post("/consultation/consultant/queue/", response_model=ConsultationQueueDTO)
def add_consultation_queue(consultant_queue: ConsultationQueueDTO,
                           repo: ConsultantRepository = Depends(get_consultant_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    queue = repo.add_consultant_queue(consultant_queue)
    if queue is None:
        raise HTTPException(status_code=422, detail="Problem persisting consultation queue")
    return queue


@consultation_router.post("/consultation/consultant/queue/quick", response_model=ConsultationQueueDTO)
def add_quick_consultation_queue(
        quick_consult: QuickConsultDTO,
        repo: ConsultationsRepository = Depends(get_consultation_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    queue = repo.create_quick_consultation_queue(quick_consult)
    if queue is None:
        raise HTTPException(status_code=422, detail="Problem persisting consultation queue")
    return queue


@consultation_router.get(
    "/consultation/consultant/queue/by-schedule-date",
    response_model=List[ConsultationQueueDTO],
)
def get_schedule_bookings_for_date(
        schedule_id: int,
        date: date,
        current_user: Annotated[UserDTO, Depends(get_current_active_user)],
        repo: ConsultantRepository = Depends(get_consultant_repository),
):
    return repo.get_schedule_bookings_for_date(schedule_id, date)


@consultation_router.get("/consultation/icd10/", response_model=Icd10Response)
def get_icd10(skip: int = 0, limit: int = 100,
              repo: Icd10Repository = Depends(get_icd10_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    queue = repo.list(skip=skip, limit=limit)
    if queue is None:
        raise HTTPException(status_code=404, detail="ICD not found")
    return queue


@consultation_router.get("/consultation/icd10/search/", response_model=Icd10Response)
def search_icd10(keyword: str, skip: int = 0, limit: int = 100,
                 repo: Icd10Repository = Depends(get_icd10_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    queue = repo.search(keyword, skip=skip, limit=limit)
    if queue is None:
        raise HTTPException(status_code=404, detail="ICD not found")
    return queue


@consultation_router.get("/consultation/consultant/queue/detail/", response_model=ConsultationQueueDTO)
def get_consultation_booking(queue_id: int, refresh: int = 0,
                             repo: ConsultantRepository = Depends(get_consultant_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    redis = get_redis_client()
    cache_key = f"consultation:{queue_id}"
    cached_consultation = redis.get(cache_key)

    if cached_consultation and refresh == 0:
        cached_text = (
            cached_consultation.decode("utf-8")
            if isinstance(cached_consultation, (bytes, bytearray))
            else cached_consultation
        )
        consultation = json.loads(cached_text)

        return JSONResponse(status_code=status.HTTP_200_OK, content=consultation)

    queue = repo.get_consultation_queue_by_id(queue_id)
    if queue is None:
        raise HTTPException(status_code=404, detail="Consultation Booking not found")
    safe_data = jsonable_encoder(queue)
    redis.set(cache_key, json.dumps(safe_data), ex=300)

    return queue


@consultation_router.get("/consultation/consultant/queue/", response_model=List[ConsultationQueueDTO])
def get_consultation_booking(
        consultant_id: int = 0,
        client_id=0,
        start_date='',
        last_date='',
        status: str = QueueStatus.Processed,
        in_hour_id: int = 0,
        branch_id: int = Query(...),
        repo: ConsultantRepository = Depends(get_consultant_repository),*,
        current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    if consultant_id == 0:
        consultant = repo.get_consultant_by_user_id(current_user.id)
        consultant_id = consultant.id if consultant else 0

    return repo.get_consultant_queue(
        consultant_id,
        client_id,
        start_date,
        last_date,
        in_hour_id,
        status,
        branch_id
    )


# Clinical Examination CRUD operations
def get_clinical_examination_repository(db: Session = Depends(get_db)) -> ClinicalExaminationRepository:
    return ClinicalExaminationRepository(db)


# Create Clinical Examination
@consultation_router.post("/clinical_examinations/", response_model=ClinicalExaminationDTO)
def create_clinical_exam(clinical_examination: ClinicalExaminationDTO,
                         repo: ConsultantRepository = Depends(get_clinical_examination_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    return repo.create(clinical_examination)


# Get Clinical Examination by ID
@consultation_router.get("/clinical_examinations/{clinical_examination_id}", response_model=ClinicalExaminationDTO)
def read_clinical_examination(clinical_examination_id: int,
                              repo: ConsultantRepository = Depends(get_clinical_examination_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    db_clinical_examination = repo.get_clinical_examination(clinical_examination_id=clinical_examination_id)
    if db_clinical_examination is None:
        raise HTTPException(status_code=404, detail="Clinical Examination not found")
    return db_clinical_examination


# Update Clinical Examination
@consultation_router.put("/clinical_examinations/{clinical_examination_id}", response_model=ClinicalExaminationDTO)
def update_clinical_exam(clinical_examination_id: int, clinical_examination: ClinicalExaminationDTO,
                         repo: ConsultantRepository = Depends(get_clinical_examination_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    db_clinical_examination = repo.update_clinical_examination(clinical_examination_id=clinical_examination_id,
                                                               clinical_examination=clinical_examination)
    if db_clinical_examination is None:
        raise HTTPException(status_code=404, detail="Clinical Examination not found")
    return db_clinical_examination


# Delete Clinical Examination
@consultation_router.delete("/clinical_examinations/{clinical_examination_id}")
def delete_clinical_examination(clinical_examination_id: int,
                                repo: ConsultantRepository = Depends(get_clinical_examination_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    db_clinical_examination = repo.delete_clinical_examination(clinical_examination_id=clinical_examination_id)
    if db_clinical_examination is None:
        raise HTTPException(status_code=404, detail="Clinical Examination not found")
    return {"message": "Clinical Examination deleted successfully"}


@consultation_router.get("/internal-systems/", response_model=List[str])
def read_internal_systems(repo: ConsultantRepository = Depends(get_consultant_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    internal_systems = repo.get_internal_systems()
    if internal_systems is None:
        raise HTTPException(status_code=404, detail="Internal not found")
    return internal_systems


# GET all consultations
def get_consultations_repository(db: Session = Depends(get_db)) -> ConsultationsRepository:
    return ConsultationsRepository(db)


@consultation_router.get("/consultation/",
                         response_model=List[ConsultationDetailDTO],
                         tags=["Service", "Consultation"],
                         summary="Get a list of consultations",
                         description="Retrieve paginated service consultation with optional skip and limit"
                         )
def list_consultations(
        repo: ConsultationsRepository = Depends(get_consultations_repository),
        skip: int = 0,
        limit: int = 100,
        client_id: int = 0,*, 
        current_user: Annotated[UserDTO, Depends(get_current_active_user)],
):
    return repo.get_all(skip=skip, limit=limit, client_id=client_id)


# GET a single consultation by ID
@consultation_router.get("/consultation/report/",
                         tags=["Service", "Consultation"],
                         summary="Get a list of consultations",
                         description="Retrieve consultation by ID",
                         response_model=ConsultationDetailDTO
                         )
def get_consultation(
        privileged_user: Annotated[UserDTO, Depends(require_access_privilege(14))],
        consultation_id: int,
        current_user: Annotated[UserDTO, Depends(get_current_active_user)],
        repo: ConsultationsRepository = Depends(get_consultations_repository),
):
    consultation = repo.get_consultation_details_by_queue_id(consultation_id)
    if not consultation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Consultation not found")
    return consultation


# GET consultation case-files
@consultation_router.get("/consultation/case-files/",
                         tags=["Case Files", "Consultation"],
                         summary="Get a list of consultation case files",
                         description="Retrieve consultation by a collection of variables",
                         response_model=List[ConsultationDTO]
            )
def get_consultation_case_files(
        privileged_user: Annotated[UserDTO, Depends(require_access_privilege(14))],
        branch_id: int = Query(...),
        client_id: int = 0,
        limit: int = 100,
        skip: int = 0,
        case_status: str = 'Open',
        consultation_type: ConsultationType = ConsultationType.base_case,*, 
        current_user: Annotated[UserDTO, Depends(get_current_active_user)],
        repo: ConsultationsRepository = Depends(get_consultations_repository),
):
    case_files = repo.get_consultation_case_files(
        client_id=client_id,
        consultation_type=consultation_type,
        limit=limit,
        skip=skip,
        case_status=case_status,
        branch_id=branch_id,
    )

    if not case_files:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Consultation not found")
    return case_files


@consultation_router.get("/consultation/case-files/history/",
                         tags=["Case Files", "History", "Consultation"],
                         summary="Get a list of consultation case files",
                         description="Retrieve consultation by a collection of variables",
                         response_model=List[ConsultationDTO]
                         )
def get_case_follow_ups(
        privileged_user: Annotated[UserDTO, Depends(require_access_privilege(14))],
        case_id: int = 0,
        limit: int = 100,
        skip: int = 0,
        case_status: str = 'Open',*, 
        current_user: Annotated[UserDTO, Depends(get_current_active_user)],
        repo: ConsultationsRepository = Depends(get_consultations_repository),
) -> List[ConsultationDTO]:
    follow_ups = repo.get_follow_up_consultation(
        consultation_id=case_id,
        limit=limit,
        skip=skip,
        case_status=case_status
    )
    if not follow_ups:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Consultation not found")
    return follow_ups


# POST create a new consultation
@consultation_router.post("/consultation/",
                          tags=["Service", "Consultation"],
                          summary="Add consultations",
                          description="create consultation record",
                          response_model=ConsultationDTO,
                          status_code=status.HTTP_201_CREATED
                          )
def create_consultation(
        privileged_user: Annotated[UserDTO, Depends(require_access_privilege(14))],
        consultation_data: ConsultationDetailDTO,
        current_user: Annotated[UserDTO, Depends(get_current_active_user)],
        repo: ConsultationsRepository = Depends(get_consultations_repository),
):
    return repo.create(consultation_data, created_by=privileged_user)


# put update an existing consultation
@consultation_router.put("/{consultation_id}", response_model=ConsultationDTO)
def update_consultation(
        consultation_id: int,
        consultation_data: ConsultationUpdate,
        repo: ConsultationsRepository = Depends(get_consultations_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    updated = repo.update(consultation_id, consultation_data)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Consultation not found")
    return updated


# DELETE a consultation
@consultation_router.delete("/{consultation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_consultation(
        consultation_id: int,
        repo: ConsultationsRepository = Depends(get_consultations_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    success = repo.delete(consultation_id)
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Consultation not found")
    return None
