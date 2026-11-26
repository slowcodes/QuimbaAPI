from typing import Optional, Type

from pydantic import BaseModel, ConfigDict, Field, create_model
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import DeclarativeBase

from dtos.people import BasicPersonDTO, ClientDTO
from dtos.product import ProductDTO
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
from models.services.services import ServiceBooking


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
        if model is Appointment and column.name == "created_at":
            continue
        if model is DonorScreening and column.name == "screened_by":
            continue
        if model is Donations and column.name == "collected_by":
            continue
        if model is Crossmatch and column.name == "performed_by":
            continue
        if model is Issue and column.name == "issued_by":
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
        and not (model is DonorScreening and column.name == "screened_by")
        and not (model is Donations and column.name == "collected_by")
        and not (model is Crossmatch and column.name == "performed_by")
        and not (model is Issue and column.name == "issued_by")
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

# A blood component type can be associated with a product and its packages.
ComponentTypeCreateDTO = create_model(
    "ComponentTypeCreateDTO",
    __base__=BLOOD_BANK_CREATE_DTOS["component-types"],
    product=(Optional[ProductDTO], None),
)
BLOOD_BANK_CREATE_DTOS["component-types"] = ComponentTypeCreateDTO
globals()[ComponentTypeCreateDTO.__name__] = ComponentTypeCreateDTO


_blood_request_item_fields = {
    name: (field.annotation, field.default)
    for name, field in BLOOD_BANK_CREATE_DTOS["request-items"].model_fields.items()
    if name != "request_id"
}
BloodRequestItemInputDTO = create_model(
    "BloodRequestItemInputDTO",
    __config__=ConfigDict(extra="forbid"),
    **_blood_request_item_fields,
)
BloodRequestCreateDTO = create_model(
    "BloodRequestCreateDTO",
    __base__=BLOOD_BANK_CREATE_DTOS["requests"],
    items=(list[BloodRequestItemInputDTO], Field(default_factory=list)),
)
BLOOD_BANK_CREATE_DTOS["requests"] = BloodRequestCreateDTO
globals()["BloodRequestCreateDTO"] = BloodRequestCreateDTO

_issue_item_fields = {
    name: (field.annotation, field.default)
    for name, field in BLOOD_BANK_CREATE_DTOS["issue-items"].model_fields.items()
    if name != "issue_id"
}
IssueItemInputDTO = create_model(
    "IssueItemInputDTO",
    __config__=ConfigDict(extra="forbid"),
    **_issue_item_fields,
)
IssueCreateDTO = create_model(
    "IssueCreateDTO",
    __base__=BLOOD_BANK_CREATE_DTOS["issues"],
    items=(list[IssueItemInputDTO], Field(..., min_length=1)),
)
BLOOD_BANK_CREATE_DTOS["issues"] = IssueCreateDTO
globals()["IssueCreateDTO"] = IssueCreateDTO


class BloodBankUserReadDTO(BaseModel):
    id: int
    username: str
    person_id: Optional[int] = None
    person: Optional[BasicPersonDTO] = None

    model_config = ConfigDict(from_attributes=True, extra="forbid")


class IssueReadDTO(BLOOD_BANK_READ_DTOS["issues"]):
    user_issued_by: Optional[BloodBankUserReadDTO] = None
    items: list[BLOOD_BANK_READ_DTOS["issue-items"]] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True, extra="forbid")


BLOOD_BANK_READ_DTOS["issues"] = IssueReadDTO


class DonorReadDTO(BLOOD_BANK_READ_DTOS["donors"]):
    client: Optional[ClientDTO] = None

    model_config = ConfigDict(from_attributes=True, extra="forbid")


BLOOD_BANK_READ_DTOS["donors"] = DonorReadDTO


class ComponentTypeReadDTO(BLOOD_BANK_READ_DTOS["component-types"]):
    product: Optional[ProductDTO] = None

    model_config = ConfigDict(from_attributes=True, extra="forbid")


globals()["ComponentTypeReadDTO"] = ComponentTypeReadDTO
BLOOD_BANK_READ_DTOS["component-types"] = ComponentTypeReadDTO


class BloodUnitReadDTO(BLOOD_BANK_READ_DTOS["units"]):
    component: Optional[ComponentTypeReadDTO] = None

    model_config = ConfigDict(from_attributes=True, extra="forbid")


BLOOD_BANK_READ_DTOS["units"] = BloodUnitReadDTO


class BloodRequestCrossmatchReadDTO(BLOOD_BANK_READ_DTOS["crossmatches"]):
    blood_unit: Optional[BloodUnitReadDTO] = None

    model_config = ConfigDict(from_attributes=True, extra="forbid")


class BloodRequestItemReadDTO(BLOOD_BANK_READ_DTOS["request-items"]):
    component_type: Optional[BLOOD_BANK_READ_DTOS["component-types"]] = None

    model_config = ConfigDict(from_attributes=True, extra="forbid")


class BloodRequestReadDTO(BLOOD_BANK_READ_DTOS["requests"]):
    client: Optional[ClientDTO] = None
    requested_by_user: Optional[BloodBankUserReadDTO] = None
    crossmatches: list[BloodRequestCrossmatchReadDTO] = Field(default_factory=list)
    items: list[BloodRequestItemReadDTO] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True, extra="forbid")


globals()["BloodRequestReadDTO"] = BloodRequestReadDTO
BLOOD_BANK_READ_DTOS["requests"] = BloodRequestReadDTO


class AppointmentReadDTO(BLOOD_BANK_READ_DTOS["appointments"]):
    donor: Optional[DonorReadDTO] = None
    screening: Optional[BLOOD_BANK_READ_DTOS["donor-screenings"]] = None

    model_config = ConfigDict(from_attributes=True, extra="forbid")


BLOOD_BANK_READ_DTOS["appointments"] = AppointmentReadDTO


DonationAppointmentReadDTO = create_model(
    "DonationAppointmentReadDTO",
    __base__=BLOOD_BANK_READ_DTOS["appointments"],
    donor=(Optional[DonorReadDTO], None),
)


class DonationReadDTO(BLOOD_BANK_READ_DTOS["donations"]):
    appointment: Optional[DonationAppointmentReadDTO] = None
    collector: Optional[BloodBankUserReadDTO] = None

    model_config = ConfigDict(from_attributes=True, extra="forbid")


BLOOD_BANK_READ_DTOS["donations"] = DonationReadDTO


class DonorScreeningReadDTO(BLOOD_BANK_READ_DTOS["donor-screenings"]):
    donor: Optional[DonorReadDTO] = None
    appointment: Optional[BLOOD_BANK_READ_DTOS["appointments"]] = None
    test_booking: Optional[
        _read_schema_for_model(ServiceBooking, "DonorScreeningTestBookingReadDTO")
    ] = None

    model_config = ConfigDict(from_attributes=True, extra="forbid")


BLOOD_BANK_READ_DTOS["donor-screenings"] = DonorScreeningReadDTO
