from datetime import datetime
from inspect import Parameter, Signature
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from db import get_db
from dtos.bloodbank import (
    BLOOD_BANK_CREATE_DTOS,
    BLOOD_BANK_READ_DTOS,
    BLOOD_BANK_RESOURCES,
    BLOOD_BANK_UPDATE_DTOS,
)
from models.bloodbank import (
    Appointment,
    AuditLog,
    BloodRequest,
    BloodRequestItem,
    BloodUnit,
    ComponentType,
    Crossmatch,
    DonorScreening,
    Donations,
    Donors,
    Issue,
    IssueItem,
)
from models.product import Product, ProductPackage
from models.sales import SalesPriceCode
from repos.bloodbank_repository import BloodBankRepository
from security.dependencies import get_current_active_user


bloodbank_router = APIRouter(
    prefix="/api/blood-bank",
    tags=["Blood Bank"],
    dependencies=[Depends(get_current_active_user)],
)


@bloodbank_router.get(
    "/banks/{bank_id}/temperature-logs",
    response_model=list[BLOOD_BANK_READ_DTOS["temperature-logs"]],
    name="list_bank_temperature_logs",
)
def list_bank_temperature_logs(
    bank_id: int = Path(..., ge=1),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user),
):
    logs = BloodBankRepository(db).list_temperature_logs_for_bank(
        bank_id=bank_id,
        skip=skip,
        limit=limit,
    )
    if logs is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Blood bank not found",
        )
    return logs


def _route_endpoint(name, parameters, handler):
    def endpoint(**kwargs):
        return handler(**kwargs)

    endpoint.__name__ = name
    endpoint.__qualname__ = name
    endpoint.__signature__ = Signature(parameters=parameters)
    return endpoint


def _path_parameters(model):
    return [
        Parameter(
            column.name,
            Parameter.POSITIONAL_OR_KEYWORD,
            default=Path(..., ge=1),
            annotation=int,
        )
        for column in model.__table__.primary_key.columns
    ]


def _dependency_parameters():
    return [
        Parameter(
            "db",
            Parameter.POSITIONAL_OR_KEYWORD,
            default=Depends(get_db),
            annotation=Session,
        ),
        Parameter(
            "current_user",
            Parameter.POSITIONAL_OR_KEYWORD,
            default=Depends(get_current_active_user),
        ),
    ]


def _primary_key(model, kwargs):
    return {
        column.name: kwargs[column.name]
        for column in model.__table__.primary_key.columns
    }


def _register_resource(resource_path, model):
    create_dto = BLOOD_BANK_CREATE_DTOS[resource_path]
    update_dto = BLOOD_BANK_UPDATE_DTOS[resource_path]
    read_dto = BLOOD_BANK_READ_DTOS[resource_path]
    resource_router = APIRouter(prefix=f"/{resource_path}")

    def list_records(
        skip: int,
        limit: int,
        db: Session,
        current_user,
        branch_id: Optional[int] = None,
        bank_id: Optional[int] = None,
        unit: Optional[int] = None,
    ):
        repository = BloodBankRepository(db)
        if model is Donors:
            return repository.list_donors(
                skip=skip,
                limit=limit,
                branch_id=branch_id,
            )
        return repository.list_records(
            model,
            skip=skip,
            limit=limit,
            bank_id=bank_id if model is BloodUnit else None,
            unit_id=unit if model is Crossmatch else None,
        )

    list_parameters = [
        Parameter(
            "skip",
            Parameter.POSITIONAL_OR_KEYWORD,
            default=Query(0, ge=0),
            annotation=int,
        ),
        Parameter(
            "limit",
            Parameter.POSITIONAL_OR_KEYWORD,
            default=Query(100, ge=1, le=500),
            annotation=int,
        ),
    ]
    if model is Donors:
        list_parameters.append(
            Parameter(
                "branch_id",
                Parameter.POSITIONAL_OR_KEYWORD,
                default=Query(None, ge=1),
                annotation=Optional[int],
            )
        )
    elif model is BloodUnit:
        list_parameters.append(
            Parameter(
                "bank_id",
                Parameter.POSITIONAL_OR_KEYWORD,
                default=Query(None, ge=1),
                annotation=Optional[int],
            )
        )
    elif model is Crossmatch:
        list_parameters.append(
            Parameter(
                "unit",
                Parameter.POSITIONAL_OR_KEYWORD,
                default=Query(None, ge=1),
                annotation=Optional[int],
            )
        )
    list_parameters.extend(_dependency_parameters())
    list_endpoint = _route_endpoint(
        f"list_{model.__name__}",
        list_parameters,
        list_records,
    )
    resource_router.add_api_route(
        "",
        list_endpoint,
        methods=["GET"],
        response_model=list[read_dto],
        name=f"list_{resource_path.replace('-', '_')}",
    )

    path_parameters = _path_parameters(model)
    path = "/" + "/".join(f"{{{parameter.name}}}" for parameter in path_parameters)

    def get_record(db: Session, current_user, **kwargs):
        record = BloodBankRepository(db).get_record(model, _primary_key(model, kwargs))
        if record is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"{model.__name__} not found",
            )
        return record

    get_endpoint = _route_endpoint(
        f"get_{model.__name__}",
        [*path_parameters, *_dependency_parameters()],
        get_record,
    )
    resource_router.add_api_route(
        path,
        get_endpoint,
        methods=["GET"],
        response_model=read_dto,
        name=f"get_{resource_path.replace('-', '_')}",
    )

    if model is not AuditLog:
        def create_record(payload, db: Session, current_user):
            values = payload.model_dump(exclude_unset=True)
            if model is ComponentType:
                product_values = values.pop("product", None)
                if product_values is not None:
                    package_values_list = product_values.pop("product_package", None) or []
                    product_values.pop("id", None)
                    product = Product(**product_values)
                    db.add(product)
                    db.flush()
                    for package_values in package_values_list:
                        sales_price_code_values = package_values.pop("sales_price_code", None)
                        package_values.pop("id", None)
                        package_values.pop("product_barcode", None)
                        package_values.pop("parent_package_id", None)
                        package_values.pop("quantity_per_parent", None)
                        if sales_price_code_values is not None:
                            sales_price_code_values.pop("id", None)
                            sales_price_code = SalesPriceCode(**sales_price_code_values)
                            db.add(sales_price_code)
                            db.flush()
                            package_values["sales_price_code_id"] = sales_price_code.id
                        package_values = {
                            key: value
                            for key, value in package_values.items()
                            if key in {column.name for column in ProductPackage.__table__.columns}
                        }
                        package_values["product_id"] = product.id
                        db.add(ProductPackage(**package_values))
                    values["product_id"] = product.id
            if model is Appointment:
                values["created_at"] = datetime.utcnow()
            elif model is DonorScreening:
                values["screened_by"] = current_user.id
            elif model is Donations:
                values["collected_by"] = current_user.id
            elif model is Crossmatch:
                values["performed_by"] = current_user.id
            elif model is Issue:
                values["issued_by"] = current_user.id
                values["items"] = [
                    IssueItem(**item) for item in values.get("items", [])
                ]
            elif model is BloodRequest:
                values["items"] = [
                    BloodRequestItem(**item) for item in values.get("items", [])
                ]
            return BloodBankRepository(db).create_record(
                model, values
            )

        create_endpoint = _route_endpoint(
            f"create_{model.__name__}",
            [
                Parameter(
                    "payload",
                    Parameter.POSITIONAL_OR_KEYWORD,
                    default=Body(...),
                    annotation=create_dto,
                ),
                *_dependency_parameters(),
            ],
            create_record,
        )
        resource_router.add_api_route(
            "",
            create_endpoint,
            methods=["POST"],
            response_model=read_dto,
            status_code=status.HTTP_201_CREATED,
            name=f"create_{resource_path.replace('-', '_')}",
        )

        def update_record(payload, db: Session, current_user, **kwargs):
            record = BloodBankRepository(db).update_record(
                model,
                _primary_key(model, kwargs),
                payload.model_dump(exclude_unset=True),
            )
            if record is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"{model.__name__} not found",
                )
            return record

        update_endpoint = _route_endpoint(
            f"update_{model.__name__}",
            [
                *path_parameters,
                Parameter(
                    "payload",
                    Parameter.POSITIONAL_OR_KEYWORD,
                    default=Body(...),
                    annotation=update_dto,
                ),
                *_dependency_parameters(),
            ],
            update_record,
        )
        resource_router.add_api_route(
            path,
            update_endpoint,
            methods=["PATCH"],
            response_model=read_dto,
            name=f"update_{resource_path.replace('-', '_')}",
        )

        def delete_record(db: Session, current_user, **kwargs):
            deleted = BloodBankRepository(db).delete_record(
                model, _primary_key(model, kwargs)
            )
            if not deleted:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"{model.__name__} not found",
                )

        delete_endpoint = _route_endpoint(
            f"delete_{model.__name__}",
            [*path_parameters, *_dependency_parameters()],
            delete_record,
        )
        resource_router.add_api_route(
            path,
            delete_endpoint,
            methods=["DELETE"],
            status_code=status.HTTP_204_NO_CONTENT,
            name=f"delete_{resource_path.replace('-', '_')}",
        )

    bloodbank_router.include_router(resource_router)


for resource_path, resource_model in BLOOD_BANK_RESOURCES.items():
    _register_resource(resource_path, resource_model)
