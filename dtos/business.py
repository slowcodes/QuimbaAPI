from typing import List, Optional

from pydantic import BaseModel, ConfigDict

from models.business import BranchType


class BusinessBranchDTO(BaseModel):
    id: int
    branch_type: BranchType
    address: Optional[str] = None
    lga_id: Optional[int] = None
    phone: Optional[str] = None
    email: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class UserBusinessDTO(BaseModel):
    id: int
    business_name: str
    rc_number: str
    branches: List[BusinessBranchDTO]

    model_config = ConfigDict(from_attributes=True)
