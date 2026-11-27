from fastapi import APIRouter, Depends, HTTPException, status, Query
from security.dependencies import get_current_active_user
from dtos.auth import UserDTO
from typing import List, Annotated
from sqlalchemy.orm import Session

from db import get_db
from repos.pharmacy.pharmacy_repository import PharmacyRepository

pharmacy_router = APIRouter(
    prefix="/api/pharmacy",
    tags=["drugs", "pharmacy"]
)


def get_pharmacy_repository(db: Session = Depends(get_db)):
    return PharmacyRepository(db)


@pharmacy_router.get("/stock/")
def get_pharmacy_inventory(
                        pharmacy_id: int = Query(..., ge=1),
                        skip: int = Query(0, ge=0),
                        limit: int = Query(100, ge=1, le=500),
                        repo: PharmacyRepository = Depends(get_pharmacy_repository),
                        *,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    """Get inventory scoped to a pharmacy the current user can access."""
    return repo.pharmacy_inventory(
        pharmacy_id=pharmacy_id,
        user_id=current_user.id,
        skip=skip,
        limit=limit,
    )


@pharmacy_router.post("/packages/{package_id}/resolve")
def resolve_drug_form_package(
    package_id: int,
    product_id: int | None = Query(None),
    repo: PharmacyRepository = Depends(get_pharmacy_repository),
    *,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
):
    """Resolve a product package to its pharmacy drug-form package link."""
    try:
        package_link = repo.resolve_drug_form_package(
            package_id,
            user_id=current_user.id,
            product_id=product_id,
        )
        if package_link is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No drug form is available for package id {package_id}",
            )
        repo.db.commit()
        return {
            "id": package_link.id,
            "form_id": package_link.form_id,
            "product_package_id": package_link.product_package_id,
        }
    except HTTPException:
        raise
    except Exception as exc:
        repo.db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to resolve pharmacy package: {exc}",
        ) from exc
