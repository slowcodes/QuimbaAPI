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
from models.bloodbank import AuditLog, Donors
from repos.bloodbank_repository import BloodBankRepository
from security.dependencies import get_current_active_user


bloodbank_router = APIRouter(
    prefix="/api/blood-bank",
    tags=["Blood Bank"],
    dependencies=[Depends(get_current_active_user)],
)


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
    ):
        repository = BloodBankRepository(db)
        if model is Donors:
            return repository.list_donors(
                skip=skip,
                limit=limit,
                branch_id=branch_id,
            )
        return repository.list_records(model, skip=skip, limit=limit)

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
            return BloodBankRepository(db).create_record(
                model, payload.model_dump(exclude_unset=True)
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
