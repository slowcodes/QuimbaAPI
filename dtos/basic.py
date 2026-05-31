from datetime import datetime
from typing import Optional

from pydantic import BaseModel

from dtos.people import BasicPersonDTO
from models.transaction import TransactionType


class BasicTransactionUserDTO(BaseModel):
    id: int
    username: str
    person_id: Optional[int] = None
    person: Optional[BasicPersonDTO] = None

    class Config:
        from_attributes = True


class BasicTransactionDTO(BaseModel):
    id: Optional[int] = None
    transaction_date: Optional[datetime] = None
    transaction_time: Optional[datetime] = None
    discount: float
    referral_id: Optional[int] = None
    transaction_status: Optional[TransactionType] = None
    user: Optional[BasicTransactionUserDTO] = None

    class Config:
        from_attributes = True
