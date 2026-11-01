from typing import Annotated, List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from db import get_db
from dtos.auth import UserDTO
from dtos.business import UserBusinessDTO
from repos.business_repository import BusinessRepository
from security.dependencies import get_current_active_user


business_router = APIRouter(prefix="/api/business", tags=["Business"])


def get_business_repository(db: Session = Depends(get_db)) -> BusinessRepository:
    return BusinessRepository(db)


@business_router.get("/me", response_model=List[UserBusinessDTO])
def get_my_businesses(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    repo: BusinessRepository = Depends(get_business_repository),
):
    return repo.get_user_businesses(current_user.id)
