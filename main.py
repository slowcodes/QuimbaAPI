import logging
import asyncio
from logging.handlers import RotatingFileHandler
from pathlib import Path

from fastapi import FastAPI, Request
import uvicorn
from fastapi.exceptions import RequestValidationError
from starlette.responses import JSONResponse

from db import engine, Base
import bootstrap.db_data_init
from fastapi.middleware.cors import CORSMiddleware

from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import ORJSONResponse

from messaging.bulksmsnigeria import send_sms
from messaging.kudisms import send_kudi_sms
from messaging.resend import send_mail
from routers.pharmacy.all_pharm_router import pharm_routers
from routers.all_base_router import base_routers
from routers.sales.all import sales_router
import os

import redis

from security.dependencies import refresh_access_token
from fastapi.staticfiles import StaticFiles
from storage import UPLOADS_DIR
from services.notification_service import run_hourly_user_notification_generator
from services.daily_transaction_report_service import run_daily_transaction_report_service
from services.database_backup_service import run_database_backup_service


def configure_logging():
    log_dir = Path(os.getenv("LOG_DIR", "logs"))
    log_dir.mkdir(parents=True, exist_ok=True)

    log_file = log_dir / os.getenv("LOG_FILE", "quimba-api.log")
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()
    log_format = "%(asctime)s - %(levelname)s - %(name)s - %(message)s"

    formatter = logging.Formatter(log_format)

    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=int(os.getenv("LOG_MAX_BYTES", 10 * 1024 * 1024)),
        backupCount=int(os.getenv("LOG_BACKUP_COUNT", 5)),
    )
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    root_logger.handlers.clear()
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)

    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uvicorn_logger = logging.getLogger(logger_name)
        uvicorn_logger.handlers = root_logger.handlers
        uvicorn_logger.setLevel(log_level)
        uvicorn_logger.propagate = False


configure_logging()
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Quimba API",
    description="This API and it's accompanying documentation is developed and maintained by Business Innovation and Techonology Systems. Its provides details on how to access the identity and and biometric enrollment services.py provided by the DataTruck Platform.",
    version="0.0.1",
    terms_of_service="https://bitsystems.com.ng/quimba/terms/",
    contact={
        "name": "Business Innovation & Technology",
        "url": "https://bitsystems.com.ng/contact/",
        "email": "dp@bitsystems.com.ng",
    },
    license_info={
        "name": "Apache 2.0",
        "url": "https://www.apache.org/licenses/LICENSE-2.0.html",
    },
    default_response_class=ORJSONResponse,
)
app.add_middleware(GZipMiddleware, minimum_size=1000)

r = redis.Redis(host="localhost", port=6379, db=0)
notification_generator_task = None
daily_transaction_report_task = None
database_backup_task = None


@app.on_event("startup")
async def send_startup_email():
    if os.getenv("SEND_STARTUP_EMAIL", "false").lower() == "true":
        # send_mail(to_email='kc.ezenna@gmail.com', background=False)
        pass


@app.on_event("startup")
async def start_user_notification_generator():
    global notification_generator_task
    notification_generator_task = asyncio.create_task(run_hourly_user_notification_generator())


@app.on_event("startup")
async def start_daily_transaction_report_service():
    global daily_transaction_report_task
    daily_transaction_report_task = asyncio.create_task(run_daily_transaction_report_service())


@app.on_event("startup")
async def start_database_backup_service():
    global database_backup_task
    database_backup_task = asyncio.create_task(run_database_backup_service())


@app.on_event("shutdown")
async def stop_user_notification_generator():
    if notification_generator_task is None:
        return
    notification_generator_task.cancel()
    try:
        await notification_generator_task
    except asyncio.CancelledError:
        pass


@app.on_event("shutdown")
async def stop_daily_transaction_report_service():
    if daily_transaction_report_task is None:
        return
    daily_transaction_report_task.cancel()
    try:
        await daily_transaction_report_task
    except asyncio.CancelledError:
        pass


@app.on_event("shutdown")
async def stop_database_backup_service():
    if database_backup_task is None:
        return
    database_backup_task.cancel()
    try:
        await database_backup_task
    except asyncio.CancelledError:
        pass


# gfr for things like kft to be included in the next release, we can use the same approach as the sms, which is to run it in a separate thread so that it doesn't block the main thread. This way, we can ensure that the email sending process doesn't interfere with the responsiveness of the API.
# no result available for observation, in results,
# qr code to be included,
# whatsapp message status, on
# widal colors issues,
# send_sms()

# Define the custom exception handler
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    logger.error(f"Validation error: {exc.errors()}")
    return JSONResponse(
        status_code=422,
        content={"detail": exc.errors()},
    )


origins = [
    "http://webapp",  # Use the container name instead of localhost
    "http://webapp:80",  # Angular runs on port 80 inside its container
    "http://localhost",  # If deployed
    "http://127.0.0.1",
]
origins = ['*']
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[
        "X-Refresh-Token",
        "X-Refresh-Token-Expires-At",
        "X-Refresh-Token-Expires-In",
    ],
)


@app.middleware("http")
async def sliding_jwt_refresh(request: Request, call_next):
    response = await call_next(request)

    auth_header = request.headers.get("authorization") or request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header[len("Bearer "):].strip()
        refresh_result = refresh_access_token(token)
        if refresh_result:
            response.headers["X-Refresh-Token"] = refresh_result["token"]
            response.headers["X-Refresh-Token-Expires-At"] = refresh_result["expires_at"].isoformat()
            response.headers["X-Refresh-Token-Expires-In"] = str(refresh_result["expires_in"])

    return response


for route in pharm_routers:
    app.include_router(route, prefix='')

for route in sales_router:
    app.include_router(route, prefix='')

for route in base_routers:
    app.include_router(route, prefix='')

UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")
app.mount("/api/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="api-uploads")

# send_mail()
# send_kudi_sms()

if os.getenv("AUTO_CREATE_TABLES", "false").lower() == "true":
    Base.metadata.create_all(bind=engine)
    bootstrap.db_data_init.load_pg_data()

logger.info("Quimba has started.")

if __name__ == '__main__':

    # Set up logging

    # SQLModel.metadata.create_all(engine)
    uvicorn.run('main:app', host="0.0.0.0", port=8000, reload=True, workers=5)
