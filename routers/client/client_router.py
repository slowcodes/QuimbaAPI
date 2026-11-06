from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException
from starlette import status
import json
from fastapi.encoders import jsonable_encoder
from security.dependencies import get_current_active_user
from cache.redis import get_redis_client, decode_bytes
from dtos.people import ClientDTO, OrganisationDTO
from dtos.auth import UserDTO
from dtos.client.privacy import ClientPrivacyCreate, ClientPrivacyDTO, ClientPrivacyUpdate
from sqlalchemy.orm import Session
from db import get_db
from starlette.responses import JSONResponse

from repos.client.client_repository import ClientRepository
from repos.client.privacy_repository import ClientPrivacyRepository

client_router = APIRouter()


def get_client_repository(db: Session = Depends(get_db)) -> ClientRepository:
    return ClientRepository(db)


def get_client_privacy_repository(db: Session = Depends(get_db)) -> ClientPrivacyRepository:
    return ClientPrivacyRepository(db)


@client_router.get('/api/clients/', tags=['Clients'])
async def get_all_clients(skip: int = 0,
                    limit: int = 20, keyword: str = '', refresh: int = 0,
                    repo: ClientRepository = Depends(get_client_repository), *,
                    branch_id: int,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):

    redis = get_redis_client()
    cache_key = f"clients:{branch_id}:{skip}:{limit}:{keyword}"
    cached_clients = redis.get(cache_key)
    # cached_clients = decode_bytes(cached_clients)

    if cached_clients and refresh == 0:
        if isinstance(cached_clients, bytes):
            cached_clients = cached_clients.decode("utf-8")

        cached_clients = json.loads(cached_clients)
        return JSONResponse(status_code=status.HTTP_200_OK, content=cached_clients)

    data = repo.get_all_client(skip, limit, keyword, branch_id)
    safe_data = jsonable_encoder(data)
    redis.set(cache_key, json.dumps(safe_data), ex=300)  # Cache for 5 minutes
    # return JSONResponse(status_code=status.HTTP_200_OK, content=data)
    return data


@client_router.get('/api/clients/privacy', response_model=list[ClientPrivacyDTO], tags=['Clients', 'Privacy'])
def get_client_privacy_settings(
    client_id: int,
    repo: ClientPrivacyRepository = Depends(get_client_privacy_repository), *,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    return repo.get_by_client(client_id)


@client_router.post('/api/clients/privacy', response_model=ClientPrivacyDTO, status_code=status.HTTP_201_CREATED,
                    tags=['Clients', 'Privacy'])
def create_client_privacy_setting(
    privacy: ClientPrivacyCreate,
    repo: ClientPrivacyRepository = Depends(get_client_privacy_repository), *,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    try:
        created_privacy = repo.create(privacy)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

    if not created_privacy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")
    return created_privacy


@client_router.put('/api/clients/privacy', response_model=ClientPrivacyDTO, tags=['Clients', 'Privacy'])
def update_client_privacy_setting(
    privacy: ClientPrivacyUpdate,
    repo: ClientPrivacyRepository = Depends(get_client_privacy_repository), *,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    updated_privacy = repo.update(privacy)
    if not updated_privacy:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Client privacy setting not found")
    return updated_privacy


@client_router.get('/api/clients/client', response_model=None, tags=['Clients'])
def get_client(id: int, repo: ClientRepository = Depends(get_client_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    # return JSONResponse(status_code=status.HTTP_200_OK, content=repos.client_repository.get_client(db, id))
    return repo.get_client(id);


@client_router.post('/api/clients/enroll', response_model=None, tags=['Clients', 'Enrollment'])
def enroll_client(branch_id:int, client: ClientDTO, repo: ClientRepository = Depends(get_client_repository),
                  *,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):

    if client.id:
        update = repo.update_client(client.id, client, branch_id)
        return JSONResponse(status_code=status.HTTP_202_ACCEPTED, content=dict(
            msg='Client successfully registered with Person ID' + str(update.id)))
    enrolled_client = repo.add_client(client, branch_id)
    return JSONResponse(status_code=status.HTTP_201_CREATED, content=dict(
        msg='Client successfully registered with Person ID' + str(enrolled_client.id), data=jsonable_encoder(enrolled_client)))


@client_router.get('/api/clients/check_email', response_model=None, tags=['Clients', 'Enrollment', 'Username'])
def check_client_username(email: str, repo: ClientRepository = Depends(get_client_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):

    exist = repo.is_email_unique(email)
    return exist
    # JSONResponse(status_code=status.HTTP_202_ACCEPTED, content={'msg': exist})


@client_router.get('/api/clients/search', response_model=None, tags=['Clients', 'Search'])
def search_client(searchtext: str, repo: ClientRepository = Depends(get_client_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    return repo.search_client(searchtext)


@client_router.get('/api/staff/', tags=['Staff'])
def get_all_staff(repo: ClientRepository = Depends(get_client_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    return repo.get_all_staff()


@client_router.post('/api/staff/enroll', tags=['Staff', 'Enrollment'])
def enroll_Staff(client: ClientDTO, repo: ClientRepository = Depends(get_client_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    return repo.enroll_staff(client)


@client_router.get('/api/resources/states/', tags=['State', 'Resources'])
def get_states(repo: ClientRepository = Depends(get_client_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    res = repo.get_states()
    return res


@client_router.get('/api/resources/states/lga/', tags=['State', 'Resources', 'LGA'])
def get_state_lga(state_id: int, repo: ClientRepository = Depends(get_client_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    return repo.get_state_lga(state_id)


@client_router.get('/api/resources/occupations/', tags=['Occupation', 'Resources'])
def get_occupations(repo: ClientRepository = Depends(get_client_repository),*, 
    current_user: Annotated[UserDTO, Depends(get_current_active_user)]
):
    return repo.get_occupations()
