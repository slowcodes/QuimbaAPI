from pydantic import BaseModel

from models.client import PrivacySettingParam


class ClientPrivacyBase(BaseModel):
    setting_param: PrivacySettingParam
    setting_value: bool


class ClientPrivacyCreate(ClientPrivacyBase):
    client_id: int


class ClientPrivacyUpdate(ClientPrivacyBase):
    client_id: int


class ClientPrivacyDTO(ClientPrivacyBase):
    id: int
    client_id: int

    class Config:
        from_attributes = True
