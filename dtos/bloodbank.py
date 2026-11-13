from typing import Optional, Type

from pydantic import BaseModel, ConfigDict, create_model
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import DeclarativeBase

from dtos.people import ClientDTO
from models.bloodbank import (
    AuditLog,
    Appointment,
    Bank,
    BloodRequest,
    BloodRequestItem,
    BloodUnit,
    ComponentType,
    Crossmatch,
    DonorScreening,
    Donors,
    DonationDrive,
    Donations,
    Issue,
    IssueItem,
    StockTransfer,
    StockTransferItem,
    TemperatureLog,
    Transfusion,
    TransfusionReaction,
)


BLOOD_BANK_RESOURCES = {
    "banks": Bank,
    "temperature-logs": TemperatureLog,
    "donors": Donors,
    "appointments": Appointment,
    "donation-drives": DonationDrive,
    "requests": BloodRequest,
    "request-items": BloodRequestItem,
    "donations": Donations,
    "units": BloodUnit,
    "component-types": ComponentType,
    "crossmatches": Crossmatch,
    "donor-screenings": DonorScreening,
    "issues": Issue,
    "issue-items": IssueItem,
    "transfusions": Transfusion,
    "transfusion-reactions": TransfusionReaction,
    "stock-transfers": StockTransfer,
    "stock-transfer-items": StockTransferItem,
    "audit-logs": AuditLog,
}


def _column_python_type(column):
    if isinstance(column.type, SqlEnum) and column.type.enum_class is not None:
        return column.type.enum_class
    try:
        return column.type.python_type
    except (AttributeError, NotImplementedError):
        return object


def _schema_for_model(model: Type[DeclarativeBase], schema_name: str):
    fields = {}
    for column in model.__table__.columns:
        if column.primary_key and column.autoincrement is True:
            continue
        if column.name == "is_deleted":
            continue

        python_type = _column_python_type(column)
        if column.nullable:
            python_type = Optional[python_type]

        if column.nullable or column.default is not None or column.server_default is not None:
            default = None
        else:
            default = ...
        fields[column.name] = (python_type, default)

    return create_model(
        schema_name,
        __config__=ConfigDict(extra="forbid"),
        **fields,
    )


def _read_schema_for_model(model: Type[DeclarativeBase], schema_name: str):
    fields = {}
    for column in model.__table__.columns:
        python_type = _column_python_type(column)
        if column.nullable:
            python_type = Optional[python_type]
        fields[column.name] = (python_type, ...)

    return create_model(
        schema_name,
        __config__=ConfigDict(from_attributes=True, extra="forbid"),
        **fields,
    )


BLOOD_BANK_CREATE_DTOS = {}
BLOOD_BANK_UPDATE_DTOS = {}
BLOOD_BANK_READ_DTOS = {}

for resource_name, model in BLOOD_BANK_RESOURCES.items():
    class_name = model.__name__
    create_dto = _schema_for_model(model, f"{class_name}CreateDTO")
    update_fields = {
        column.name: (Optional[_column_python_type(column)], None)
        for column in model.__table__.columns
        if not column.primary_key and column.name != "is_deleted"
    }
    update_dto = create_model(
        f"{class_name}UpdateDTO",
        __config__=ConfigDict(extra="forbid"),
        **update_fields,
    )
    read_dto = _read_schema_for_model(model, f"{class_name}ReadDTO")

    BLOOD_BANK_CREATE_DTOS[resource_name] = create_dto
    BLOOD_BANK_UPDATE_DTOS[resource_name] = update_dto
    BLOOD_BANK_READ_DTOS[resource_name] = read_dto

    globals()[create_dto.__name__] = create_dto
    globals()[update_dto.__name__] = update_dto
    globals()[read_dto.__name__] = read_dto


class DonorReadDTO(BLOOD_BANK_READ_DTOS["donors"]):
    client: Optional[ClientDTO] = None

    model_config = ConfigDict(from_attributes=True, extra="forbid")


BLOOD_BANK_READ_DTOS["donors"] = DonorReadDTO
