from typing import List, Optional

from sqlalchemy.orm import Session

from dtos.client.privacy import ClientPrivacyCreate, ClientPrivacyDTO, ClientPrivacyUpdate
from models.client import Client, Privacy, PrivacySettingParam


class ClientPrivacyRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_client(self, client_id: int) -> List[ClientPrivacyDTO]:
        settings = (
            self.db.query(Privacy)
            .filter(Privacy.client_id == client_id)
            .order_by(Privacy.id.asc())
            .all()
        )
        return [ClientPrivacyDTO.from_orm(setting) for setting in settings]

    def get_by_client_and_param(
        self,
        client_id: int,
        setting_param: PrivacySettingParam,
    ) -> Optional[Privacy]:
        return (
            self.db.query(Privacy)
            .filter(
                Privacy.client_id == client_id,
                Privacy.setting_param == setting_param,
            )
            .order_by(Privacy.id.asc())
            .first()
        )

    def client_exists(self, client_id: int) -> bool:
        return self.db.query(Client.id).filter(Client.id == client_id).first() is not None

    def create(self, payload: ClientPrivacyCreate) -> Optional[ClientPrivacyDTO]:
        if not self.client_exists(payload.client_id):
            return None

        existing = self.get_by_client_and_param(payload.client_id, payload.setting_param)
        if existing:
            raise ValueError("Client privacy setting already exists")

        privacy = Privacy(**payload.model_dump())
        self.db.add(privacy)
        self.db.commit()
        self.db.refresh(privacy)
        return ClientPrivacyDTO.from_orm(privacy)

    def update(self, payload: ClientPrivacyUpdate) -> Optional[ClientPrivacyDTO]:
        privacy = self.get_by_client_and_param(payload.client_id, payload.setting_param)
        if not privacy:
            if not self.client_exists(payload.client_id):
                return None

            privacy = Privacy(**payload.model_dump())
            self.db.add(privacy)
            self.db.commit()
            self.db.refresh(privacy)
            return ClientPrivacyDTO.from_orm(privacy)

        privacy.setting_value = payload.setting_value
        self.db.add(privacy)
        self.db.commit()
        self.db.refresh(privacy)
        return ClientPrivacyDTO.from_orm(privacy)
