# QuimbaAPI

Backend API for the Quimba platform. This service exposes endpoints for laboratory workflows, consultations, pharmacy, sales, transactions, service bookings, and supporting administrative operations. It is built with FastAPI, SQLAlchemy, and Redis.

## Features
- Laboratory services, queues, and results
- Service booking and consultation flows
- Transactions, payments, bundles, and referrals
- Pharmacy operations and sales
- Redis caching for frequently accessed endpoints
- OpenAPI docs via FastAPI

## Tech Stack
- Python 3.11
- FastAPI + Uvicorn
- SQLAlchemy + Alembic
- PostgreSQL
- Redis

## Project Layout
- `main.py` - FastAPI app entrypoint
- `db.py` - database engine/session setup
- `routers/` - API routes
- `repos/` - data access and domain logic
- `models/` - SQLAlchemy models
- `dtos/` - Pydantic DTOs
- `alembic/` - migrations
- `cache/` - Redis integration
- `tests/` - test suite

## Requirements
- Python 3.11
- PostgreSQL
- Redis

Install dependencies:
```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Configuration
This app expects a `DATABASE_URL` environment variable:
```
DATABASE_URL=postgresql://USER:PASSWORD@HOST:PORT/DBNAME
```

Optional Resend startup email configuration:
```
RESEND_API_KEY=re_...
RESEND_FROM_EMAIL=Your App <noreply@yourdomain.com>
RESEND_TO_EMAIL=recipient@example.com
SEND_STARTUP_EMAIL=true
```

Optional database backup configuration:
```
DATABASE_BACKUP_TIME=23:30
DATABASE_BACKUP_LOCAL_DIR=backups/database
DATABASE_BACKUP_EXTERNAL_DIR=/app/backups
```

Redis is assumed to be available at `localhost:6379` by default (see `main.py`).

## Run Locally
```bash
export DATABASE_URL=postgresql://quimba:secretofthesand@localhost:5432/postgres
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

OpenAPI docs:
- Swagger UI: `http://localhost:8000/docs`
- Redoc: `http://localhost:8000/redoc`

## Run With Docker Compose
This repo includes a `docker-compose.yml` that starts the API, PostgreSQL, Redis, and a webapp container:

```bash
docker compose up
```

The API container already has `DATABASE_URL` configured to talk to the `db` service.
Resend email settings are read from the local `.env` file by Docker Compose and passed into the API container at runtime. The `.env` file is intentionally excluded from Docker images by `.dockerignore`, so production hosts must have their own `.env` file or equivalent environment variables before starting Compose.

Uploaded files are served by the API on both `/uploads/...` and `/api/uploads/...`.
When running with Docker Compose, the API stores uploads in `/app/uploads`, backed by the `app_uploads` named volume so files remain available across container restarts.
Database backups run daily at 23:30. In Docker Compose, backups are written to `/app/backups`, backed by the `app_backups` named volume. Outside a container, backups are written under `backups/database` in the application directory unless `DATABASE_BACKUP_LOCAL_DIR` is set.

## Database Initialization
On startup, the app:
- creates tables (see `main.py`)
- runs a bootstrap data loader (`bootstrap/db_data_init.py`)

If you are using Alembic migrations, ensure the database is aligned with your migration history.

## Testing
There are tests under `tests/`.

```bash
pytest
```

## Blood-bank dashboard

`GET /api/bloodbank/dashboard?period=week&bank_id=1&timezone=Africa/Lagos`
returns the blood-bank dashboard response. It requires an authenticated user.
`period` accepts `today`, `week` (Monday through Sunday), or `month`; it
defaults to `week`. `bank_id` is optional and can only select a bank in a branch
assigned to the user. Without it, the response aggregates all non-deleted banks
in the user's assigned branches. `timezone` is an optional IANA timezone; when
omitted, the authenticated user's timezone is used if available, otherwise UTC.
`limit` controls the latest request queue and recent-donation list (default 20,
maximum 100).

Period boundaries are local calendar midnights converted to UTC. The previous
comparison window is the immediately preceding UTC interval of exactly the
same duration. Inventory includes non-deleted, unexpired units in
`AVAILABLE`, `RESERVED`, `QUARANTINE`, or `RETURNED` status; `total_units`
includes those four statuses, while available/reserved metrics count only their
matching status. Expiring units are current inventory expiring before the
midnight starting the eighth local calendar day (today and the next six days).
The current request schema only has `STARTED`, `COMPLETED`, `ABORTED`, and
`DISCARDED` statuses, so `STARTED` is treated as active/pending and
`COMPLETED`, `ABORTED`, and `DISCARDED` are terminal. Urgency order is
emergency, urgent, then routine.

The codebase does not define a cross-component volume conversion. For this
dashboard, **one collected unit is 450 mL** (the standard whole-blood bag
volume); fractional results are rounded to one decimal place. Collection
activity includes `STARTED` and `COMPLETED` donations so a newly created
donation appears on the next read, while aborted/discarded donations do not
count toward collected volume. The total-inventory change compares current
eligible units collected in each window; donor changes compare donor clients'
person enrollment dates. The endpoint does not cache responses.

Example successful response:

```json
{
  "period": "week",
  "period_start": "2026-11-09T00:00:00Z",
  "period_end": "2026-11-16T00:00:00Z",
  "last_updated_at": "2026-11-10T09:30:00Z",
  "metrics": {
    "total_units": 1284,
    "total_units_change_percent": 8.2,
    "pending_requests": 18,
    "urgent_requests": 5,
    "registered_donors": 2486,
    "registered_donors_change_percent": 12.4,
    "expiring_units": 24
  },
  "inventory": {
    "total_units": 1284,
    "available_units": 1102,
    "reserved_units": 182,
    "available_percent": 85.8,
    "reserved_percent": 14.2,
    "groups": [{"blood_group": "A", "rh_factor": "POS", "units": 340}]
  },
  "donation_activity": {
    "units_collected": 344.0,
    "change_percent": 9.6,
    "daily": [{"date": "2026-11-10", "day_label": "Tue", "units": 34.0}]
  },
  "request_queue": [{
    "request": {
      "id": 4108,
      "blood_group": "O",
      "rh_factor": "NEG",
      "urgency_level": "EMERGENCY",
      "status": "STARTED",
      "requested_at": "2026-11-10T08:42:00Z",
      "needed_by": "2026-11-10T12:00:00Z",
      "clinical_indication": null
    },
    "facility": "St. Mary's Medical Center",
    "component": "Packed red cells",
    "units": 4,
    "received_at": "2026-11-10T08:42:00Z",
    "received_label": "12 min ago"
  }],
  "expiring_units": [{
    "unit": {
      "id": 88021,
      "blood_group": "O",
      "rh_factor": "POS",
      "volume_ml": 450,
      "status": "AVAILABLE",
      "collected_at": "2026-10-28T10:00:00Z",
      "expires_at": "2026-11-12T00:00:00Z",
      "donation_id": 73018,
      "component_type_id": 1,
      "bank_id": 1
    },
    "component": "Red blood cells",
    "days_until_expiry": 2
  }],
  "recent_donations": [{
    "donation": {
      "id": 73018,
      "appointment_id": 73018,
      "donor_id": 2001,
      "donation_type": "WHOLE_BLOOD",
      "status": "COMPLETED",
      "collected_at": "2026-11-10T09:18:00Z",
      "volume_ml": 450,
      "drive_id": 1,
      "bag_lot_number": "DEMO-73018",
      "adverse_reaction": false,
      "reaction_notes": null,
      "is_deleted": false
    },
    "donor": {"id": 2001, "display_name": "Jordan Lee"},
    "blood_group_label": "O+"
  }]
}
```

Example error response (invalid period, HTTP 400):

```json
{"detail": "Invalid period. Expected today, week, or month."}
```

## Common Issues
- **Missing DATABASE_URL**: `db.py` reads `DATABASE_URL` from the environment. Set it before starting the app.
- **Redis not running**: some endpoints use caching. Start Redis or update `main.py` to point to your Redis host.
- **Migrations vs create_all**: `main.py` calls `Base.metadata.create_all`. If you rely on Alembic, consider removing that in production environments.

## Notes for Contributors
- Repositories in `repos/` encapsulate database access and business logic.
- Routers in `routers/` should remain thin; keep data access inside repositories.
- DTOs in `dtos/` define API shapes and serialization.
