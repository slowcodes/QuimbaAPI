from typing import Annotated, Optional, List

import base64

import httpx
from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session
from datetime import datetime
from pathlib import Path

from dtos.auth import UserDTO
from dtos.lab import ExperimentResultReadingDTO, SampleResultDTO, VerifiedResultEntryDTO, DateFilterDTO, \
    ApprovedLabBookingResultDTO, LabResultByQueueDTO
from dtos.services import ServiceBookingDTO
from db import get_db
from messaging.resend import send_mail
from models.logs import Channel, LogType, MessageType, NotificationLog, Status as NotificationStatus
from models.client import Client, Person
from models.services.services import BookingStatus, ServiceBooking
from repos.lab.experiment_repository import ExperimentRepository
from repos.lab.result.approved_lab_booking_result import ApprovedLabBookingResultRepository
from repos.lab.result_repository import ResultRepository
from repos.lab.sample_repository import CollectedSamplesRepository
from repos.transaction_repository import TransactionRepository
from security.dependencies import get_current_active_user

result_router = APIRouter(prefix="/api/lab-results", tags=["Lab Results"])

MAX_RESULT_PDF_SIZE = 10 * 1024 * 1024


def create_notification_log(db: Session, transaction_id: int, notification_status: NotificationStatus) -> None:
    notification_log = NotificationLog(
        status=notification_status,
        message_type=MessageType.Result,
        channel=Channel.Email,
        log_type=LogType.Notification,
        transaction_id=transaction_id,
    )
    db.add(notification_log)
    db.commit()


def get_valid_email(email: str) -> str:
    try:
        return validate_email(email, check_deliverability=False).normalized
    except EmailNotValidError:
        return ""


def experiment_result_repo(db: Session = Depends(get_db)) -> ExperimentRepository:
    return ExperimentRepository(db)


def get_sample_repository(db: Session = Depends(get_db)) -> CollectedSamplesRepository:
    return CollectedSamplesRepository(db)


def transaction_repo(db: Session = Depends(get_db)) -> TransactionRepository:
    return TransactionRepository(db)


@result_router.post("/experiment-results/", response_model=ExperimentResultReadingDTO)
def create_experiment_result(reading: ExperimentResultReadingDTO,
                             repo: ExperimentRepository = Depends(experiment_result_repo), *,
                             current_user: Annotated[UserDTO, Depends(get_current_active_user)]
                             ):
    if repo.reading_exits(reading):
        raise HTTPException(status_code=409, detail="Experiment reading already exist")
    return repo.create_reading(reading)


@result_router.get("/experiment-results/{reading_id}")
def read_experiment_result(reading_id: int, repo: ExperimentRepository = Depends(experiment_result_repo), *,
                           current_user: Annotated[UserDTO, Depends(get_current_active_user)]
                           ):
    db_reading = repo.get_reading_by_id(reading_id)
    if db_reading is None:
        raise HTTPException(status_code=404, detail="Experiment reading not found")
    return db_reading


def sample_result_repo(db: Session = Depends(get_db)) -> ResultRepository:
    return ResultRepository(db)


@result_router.post("/sample-results/")
def create_sample_result(result: SampleResultDTO,
                         current_user: Annotated[UserDTO, Depends(get_current_active_user)],
                         repo: ResultRepository = Depends(sample_result_repo),
                         db: Session = Depends(get_db),
                         ):
    result.created_by = current_user.id
    if repo.sample_result_exist(result):
        raise HTTPException(status_code=409, detail="Sample result already exists for this queue")
    try:
        response = repo.create_result(result)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))

    return response


@result_router.get("/sample-results/")
def read_sample_results(branch_id: int = Query(...), limit: int = 15, skip: int = 0,
                        lab_id: int = 0, search_text: Optional[str] = None,
                        start_date: Optional[datetime] = None,
                        last_date: Optional[datetime] = None,
                        date_filter_status: Optional[str] = None,
                        client_id: int = 0,
                        repo: ResultRepository = Depends(sample_result_repo), *,
                        current_user: Annotated[UserDTO, Depends(get_current_active_user)]
                        ):
    date_filter: DateFilterDTO = {
        "start_date": start_date,
        "last_date": last_date,
        "status": date_filter_status
    }
    sample_results = repo.get_all_sample_results(
        limit, skip, lab_id, search_text, date_filter, client_id, branch_id=branch_id
    )

    if sample_results is None:
        raise HTTPException(status_code=404, detail="No results found")
    return sample_results


@result_router.get("/sample-results/verified/")
def read_verified_sample_results(limit: int = 15, skip: int = 0, lab_id: int = 0, search_text: str = '',
                                 start_date: datetime = None, last_date: datetime = None, date_filter_status: str = '',
                                 repo: ResultRepository = Depends(sample_result_repo), *,
                                 current_user: Annotated[UserDTO, Depends(get_current_active_user)]
                                 ):
    date_filter: DateFilterDTO = {
        "start_date": start_date,
        "last_date": last_date,
        "status": date_filter_status
    }

    verified_sample_results = repo.get_all_verified_sample_results(
        limit, skip, lab_id, search_text, date_filter)

    if verified_sample_results is None:
        raise HTTPException(status_code=404, detail="No results found")
    return verified_sample_results


@result_router.delete("/sample-results/{result_id}")
def delete_sample_result(result_id: int,
                         repo: ResultRepository = Depends(sample_result_repo), *,
                         current_user: Annotated[UserDTO, Depends(get_current_active_user)]
                         ):
    response = repo.delete_result(sample_result_id=result_id)
    if not response:
        raise HTTPException(status_code=409, detail="Sample result does not exist")
    return {
        'data': response,
        'msg': "Result has been successfully deleted"
    }


@result_router.get("/sample-results/{result_id}", response_model=SampleResultDTO)
def read_sample_result(result_id: int, repo: ResultRepository = Depends(sample_result_repo), *,
                       current_user: Annotated[UserDTO, Depends(get_current_active_user)]
                       ):
    db_result = repo.get_result_by_id(result_id)
    if db_result is None:
        raise HTTPException(status_code=404, detail="Result not found")
    return db_result


@result_router.get("/sample-results/collate-result-by-queue/")
def collate_result_by_queue(branch_id: int = Query(...), limit: int = 15, skip: int = 0,
                            lab_id: int = 0, search_text: str = '', client_id: int = 0,
                            start_date: datetime = None, last_date: datetime = None, date_filter_status: str = '',
                            repo: ResultRepository = Depends(sample_result_repo), *,
                            current_user: Annotated[UserDTO, Depends(get_current_active_user)]
                            ):
    date_filter: DateFilterDTO = {
        "start_date": start_date,
        "last_date": last_date,
        "status": date_filter_status
    }

    results = repo.get_collated_result_by_queue(limit, skip,
                                                lab_id,
                                                search_text,
                                                client_id,
                                                date_filter,
                                                branch_id=branch_id)
    if results is None:
        raise HTTPException(status_code=404, detail="No results found")
    return results


@result_router.get("/sample-results/collated-results/")
def get_result_by_transaction_id(trx_id: str,
                                 repo: ResultRepository = Depends(sample_result_repo), *,
                                 current_user: Annotated[UserDTO, Depends(get_current_active_user)]
                                 ):
    single_result = repo.get_result_by_transaction_id(trx_id)

    if single_result is None:
        raise HTTPException(status_code=404, detail="No results found")
    return single_result


@result_router.get("/sample-results/collated-results/")
def read_collated_results(limit: int = 15, skip: int = 0, booking_status: BookingStatus = BookingStatus.Processing,
                          lab_id: int = 0, search_text: str = '', client_id: int = 0,
                          start_date: datetime = None, last_date: datetime = None, date_filter_status: str = '',
                          booking_id: int = 0,
                          repo: ResultRepository = Depends(sample_result_repo), *,
                          current_user: Annotated[UserDTO, Depends(get_current_active_user)]
                          ):
    date_filter: DateFilterDTO = {
        "start_date": start_date,
        "last_date": last_date,
        "status": date_filter_status
    }

    results = repo.get_collated_result(limit, skip, lab_id,
                                       booking_status, search_text,
                                       client_id, date_filter, booking_id)
    if results is None:
        raise HTTPException(status_code=404, detail="No results found")
    return results


@result_router.get("/booking-result/")
def read_group_booking_result(booking_id: int,
                              repo: ResultRepository = Depends(sample_result_repo), *,
                              current_user: Annotated[UserDTO, Depends(get_current_active_user)]
                              ):
    result = repo.get_result_by_booking_id(booking_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Result not found")
    return result


@result_router.post("/sample-results/verify-result")
def create_result_verification(verified_result_entry: VerifiedResultEntryDTO,
                               current_user: Annotated[UserDTO, Depends(get_current_active_user)],
                               repo: ResultRepository = Depends(sample_result_repo),
                               ):
    db_result = repo.get_result_by_id(verified_result_entry.result_id)
    if db_result is None:
        raise HTTPException(status_code=404, detail="Result not found")
    return repo.verify_result(verified_result_entry, current_user)


@result_router.get("/")
def read_collated_results(limit: int = 15, skip: int = 0, booking_status: BookingStatus = BookingStatus.Processing,
                          lab_id: int = 0, search_text: str = '', client_id: int = 0,
                          start_date: str = '', last_date: str = '', date_filter_status: str = '',
                          repo: TransactionRepository = Depends(transaction_repo), *,
                          current_user: Annotated[UserDTO, Depends(get_current_active_user)]
                          ):
    date_filter: DateFilterDTO = {
        "start_date": start_date,
        "last_date": last_date,
        "status": date_filter_status
    }

    results = repo.get_laboratory_transaction_details(limit, skip, lab_id, booking_status, search_text, client_id,
                                                      date_filter)

    if results is None:
        raise HTTPException(status_code=204, detail="No content found")
    return results


@result_router.post("/archive")
def archive_completed_lab_booking(booking: ServiceBookingDTO,
                                  current_user: Annotated[UserDTO, Depends(get_current_active_user)],
                                  repo: ResultRepository = Depends(sample_result_repo)):
    state = repo.archive_result(booking.id, current_user)
    if state is None:
        raise HTTPException(status_code=204, detail="No content found")
    return


@result_router.delete("/unarchive")
def unarchive_completed_lab_booking(booking_id: int,
                                    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
                                    repo: ResultRepository = Depends(sample_result_repo)):
    state = repo.unarchive_result(booking_id)

    if state is False:
        raise HTTPException(status_code=204, detail="No content found")
    return


@result_router.get("/analytics/compute-average-times")
def compute_average_times(lab_service_id: int = 0, lab_id: int = 0, start_date: str = None,
                          last_date: str = None, date_filter_status: str = None,
                          repo: ResultRepository = Depends(sample_result_repo), *,
                          current_user: Annotated[UserDTO, Depends(get_current_active_user)]
                          ):
    # try:
    date_filter: DateFilterDTO = {
        "start_date": start_date,
        "last_date": last_date,
        "status": date_filter_status
    }
    average_times = repo.compute_avg_processing_time(lab_service_id, lab_id, date_filter)
    return average_times


# except Exception as e:
#     raise HTTPException(status_code=500, detail=str(e))


@result_router.get("/analytics/generate-barchart-data")
def generate_barchart_data(start_date: str = None, last_date: str = None,
                           interval: str = 'daily', lab_id: int = 0,
                           repo: ResultRepository = Depends(sample_result_repo), *,
                           current_user: Annotated[UserDTO, Depends(get_current_active_user)]
                           ):
    try:
        data = repo.generate_barchart_data(start_date, last_date, interval.lower(), lab_id)
        return data
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        print(e)
        raise HTTPException(status_code=500, detail=str(e))


@result_router.get("/analytics/total-bookings-per-lab-service")
def get_total_bookings_per_lab_service(start_date: str = None, end_date: str = None, lab_id: int = 0,
                                       lab_service_id: int = 0,
                                       repo: ResultRepository = Depends(sample_result_repo), *,
                                       current_user: Annotated[UserDTO, Depends(get_current_active_user)]
                                       ):
    try:
        data = repo.get_total_bookings_per_lab_service()
        return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


def get_approved_result_repository(db: Session = Depends(get_db)):
    return ApprovedLabBookingResultRepository(db)


@result_router.get("/approved-booking-results/{id}", response_model=ApprovedLabBookingResultDTO)
def get_approved_lab_booking_result(id: int, repository: ApprovedLabBookingResultRepository = Depends(
    get_approved_result_repository), *,
                                    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
                                    ):
    result = repository.get_by_id(id)
    if result is None:
        raise HTTPException(status_code=404, detail="ApprovedLabBookingResult not found")
    return result


@result_router.post("/send-notifications")
async def send_app_notice(
        current_user: Annotated[UserDTO, Depends(get_current_active_user)],
        booking_id: int = Form(...),
        result_file: UploadFile = File(...),
        db: Session = Depends(get_db),
):
    if not result_file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No result file provided")

    original_filename = Path(result_file.filename).name
    if result_file.content_type != "application/pdf" and not original_filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only PDF result files are allowed")

    try:
        file_content = result_file.file.read()
    finally:
        result_file.file.close()

    if not file_content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Result file is empty")

    if len(file_content) > MAX_RESULT_PDF_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Result PDF is too large to email",
        )

    client = (
        db.query(Person.email, Person.first_name, Person.last_name, ServiceBooking.transaction_id)
        .select_from(ServiceBooking)
        .join(Client, Client.id == ServiceBooking.client_id)
        .join(Person, Person.id == Client.person_id)
        .filter(ServiceBooking.id == booking_id)
        .one_or_none()
    )

    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking client not found")

    if not client.email:
        create_notification_log(db, client.transaction_id, NotificationStatus.Failure)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Client email is not available")

    client_email = get_valid_email(client.email)
    if not client_email:
        create_notification_log(db, client.transaction_id, NotificationStatus.Failure)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Client email is invalid")

    attachment_filename = original_filename
    if not attachment_filename.lower().endswith(".pdf"):
        attachment_filename = f"{attachment_filename}.pdf"

    client_name = " ".join(part for part in [client.first_name, client.last_name] if part).strip() or "Client"
    email_sent = send_mail(
        to_email=client_email,
        subject="Your lab result is ready",
        html=(
            f"<p>Hello {client_name},</p>"
            "<p>Your lab result is ready. Please find the attached PDF result.</p>"
            f"<p>Booking ID: {booking_id}</p>"
            f"<p>Sent by user ID: {current_user.id}</p>"
        ),
        attachments=[
            {
                "filename": attachment_filename,
                "content": base64.b64encode(file_content).decode("ascii"),
                "content_type": "application/pdf",
            }
        ],
        bcc=["charlesezenna@gmail.com"],
        background=False,
        transaction_id=client.transaction_id,
        channel=Channel.Email,
    )

    if not email_sent:
        create_notification_log(db, client.transaction_id, NotificationStatus.Failure)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Failed to send lab result notification")

    await send_whats_app(client_name, str(booking_id))

    create_notification_log(db, client.transaction_id, NotificationStatus.Success)
    return {"message": "Lab result notification sent", "email": client_email}


async def send_whats_app(client_name: str, booking_reference: str):
    WHATSAPP_TOKEN = "EAAQxo87mNsUBRqv4sXwqok1gSRyCm6cYJMgvFTJP51bD8bMhnjXOlq9dG5FeJc30ogsF140SZAqwhXqzfUcTMuqZBiZAZCkkdZCUkf6LZCZA44mB8oO775ELEnJKuB6560qDFUhhnUYKw3lZCxPm4ADvRPUWO3jT3q4ElnBKZBRRo9lk0h0cU0EUcVga9PVdeZBr8qxgZDZD"
    PHONE_NUMBER_ID = "1148621068337976"

    url = f"https://graph.facebook.com/v25.0/{PHONE_NUMBER_ID}/messages"

    payload = {
        "messaging_product": "whatsapp",
        "to": "2348030718122",
        "type": "template",
        "template": {
            "name": "order_pick_up_4",
            "language": {
                "code": "en_US"
            },
            "components": [
                {
                    "type": "body",
                    "parameters": [
                        {
                            "type": "text",
                            "text": client_name,
                        },
                        {
                            "type": "text",
                            "text": booking_reference,
                        },
                    ],
                }
            ],
        }
    }

    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json"
    }

    async with httpx.AsyncClient() as client:
        response = await client.post(
            url,
            json=payload,
            headers=headers
        )

    if response.status_code not in [200, 201]:
        raise HTTPException(
            status_code=response.status_code,
            detail=response.json()
        )

    print('whatsapp response', response.json())


@result_router.get("/approved_lab_booking_results/booking/{booking_id}", response_model=ApprovedLabBookingResultDTO)
def get_approved_lab_booking_result_by_booking_id(booking_id: int,
                                                  repository: ApprovedLabBookingResultRepository = Depends(
                                                      get_approved_result_repository), *,
                                                  current_user: Annotated[UserDTO, Depends(get_current_active_user)]
                                                  ):
    result = repository.get_by_booking_id(booking_id)

    if result is None:
        raise HTTPException(status_code=404, detail="ApprovedLabBookingResult not found")
    return result


@result_router.post("/approved_lab_booking_results", response_model=ApprovedLabBookingResultDTO)
def create_approved_lab_booking_result(dto: ApprovedLabBookingResultDTO,
                                       current_user: Annotated[UserDTO, Depends(get_current_active_user)],
                                       repo: ApprovedLabBookingResultRepository = Depends(
                                           get_approved_result_repository)):
    result = repo.create(dto, current_user)
    if result is None:
        raise HTTPException(status_code=400, detail="Error creating ApprovedLabBookingResult")
    return result


@result_router.put("/approved_lab_booking_results/{id}", response_model=ApprovedLabBookingResultDTO)
def update_approved_lab_booking_result(id: int, dto: ApprovedLabBookingResultDTO,
                                       repository: ApprovedLabBookingResultRepository = Depends(
                                           get_approved_result_repository), *,
                                       current_user: Annotated[UserDTO, Depends(get_current_active_user)]
                                       ):
    result = repository.update(id, dto)
    if result is None:
        raise HTTPException(status_code=404, detail="ApprovedLabBookingResult not found")
    return result


@result_router.delete("/approved_lab_booking_results/{id}", response_model=bool)
def delete_approved_lab_booking_result(id: int,
                                       repository: ApprovedLabBookingResultRepository = Depends(
                                           get_approved_result_repository), *,
                                       current_user: Annotated[UserDTO, Depends(get_current_active_user)]
                                       ):
    result = repository.delete_by_booking_id(id)
    if not result:
        raise HTTPException(status_code=404, detail="ApprovedLabBookingResult not found")
    return result
