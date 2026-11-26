from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from db import get_db
from dtos.bloodbank_dashboard import BloodBankDashboardDTO
from repos.bloodbank_dashboard_repository import BloodBankDashboardRepository
from security.dependencies import get_current_active_user


bloodbank_dashboard_router = APIRouter(
    prefix="/api/bloodbank",
    tags=["Blood Bank Dashboard"],
)


@bloodbank_dashboard_router.get(
    "/dashboard",
    response_model=BloodBankDashboardDTO,
    summary="Get blood-bank dashboard data",
    description=(
        "Returns live, branch-authorized dashboard aggregates. No cache is used, "
        "so newly created donations appear on the next request. Periods are "
        "calendar day, Monday-based calendar week, or calendar month in the "
        "requested timezone. Previous-period changes use the immediately "
        "preceding UTC interval of equal duration. Collected volume is converted "
        "to units at 450 mL per unit."
    ),
    responses={
        400: {"description": "Invalid period, bank ID, or timezone"},
        401: {"description": "Unauthenticated"},
        403: {"description": "The user cannot access the requested bank"},
        404: {"description": "The requested bank does not exist"},
    },
)
def get_bloodbank_dashboard(
    period: str = Query("week"),
    bank_id: Optional[str] = Query(None),
    timezone_name: Optional[str] = Query(None, alias="timezone"),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user),
):
    if period not in {"today", "week", "month"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid period. Expected today, week, or month.",
        )

    parsed_bank_id = None
    if bank_id is not None:
        try:
            parsed_bank_id = int(bank_id)
        except (TypeError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid bank ID.",
            ) from exc
        if parsed_bank_id < 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid bank ID.",
            )

    effective_timezone = (
        timezone_name or getattr(current_user, "timezone", None) or "UTC"
    )
    return BloodBankDashboardRepository(db).dashboard(
        user_id=current_user.id,
        bank_id=parsed_bank_id,
        period=period,
        timezone_name=effective_timezone,
        limit=limit,
    )
