from operator import and_
from typing import List
from sqlalchemy import or_

from sqlalchemy.orm import Session

from dtos.auth import UserDTO, UserGroupDTO, PrivilegeDTO, UserGroupMemberDTO, \
    AccountDTO, SignUpResponseDTO
from models.auth import BusinessUser, User, AccountStatus, Roles, PrivilegeListing, UserGroup, UserGroupPrivilege, UserGroupMember
from models.client import Person
from security.utils import verify_password, get_password_hash, is_bcrypt_hash


class UserRepository:
    def __init__(self, session: Session):
        self.session = session
        self.cols = [
            User.id,
            User.username,
            Person.first_name,
            Person.last_name,
            Person.email,
            Person.title,
            User.status,
            User.created_at,
            User.password,
            User.person_id
        ]

        self.SECRET_KEY = "09d25e094faa6ca2556c818166b7a9563b93f7099f6f0f4caa6cf63b88e8d3e7"
        self.ALGORITHM = "HS256"
        # The commented columns caused issued. Suspects column types in the model
        # User.created_at,
        # User.last_modified,
        # User.last_login
        self.query = self.session.query(*self.cols).select_from(User). \
            join(Person, Person.id == User.person_id)

    def create_user(self, user: User):

        # user = User(**user_data)
        self.session.add(user)
        self.session.commit()
        return user

    def register_user(self, account_dto: AccountDTO, branch_id: int):
        try:
            person = Person(
                first_name=account_dto.person.first_name,
                last_name=account_dto.person.last_name,
                middle_name=account_dto.person.middle_name,
                title=account_dto.person.title,
                email=account_dto.person.email,
                phone=account_dto.person.phone,
                sex=account_dto.person.sex
            )
            self.session.add(person)
            self.session.flush()

            user = User(
                username=account_dto.username,
                password=get_password_hash(account_dto.password) if account_dto.password else None,
                status=account_dto.status,
                person_id=person.id
            )
            self.session.add(user)
            self.session.add(
                BusinessUser(
                    user=user,
                    business_branch_id=branch_id,
                )
            )
            self.session.commit()
            self.session.refresh(user)

            return AccountDTO.from_orm(user)
        except Exception as e:
            self.session.rollback()
            print(e)
            return SignUpResponseDTO(error=True, msg=f"Error registering user: {str(e)}")

    def updateSignUp(self, account_dto: AccountDTO):

        try:
            person = self.session.query(Person).filter(Person.id == account_dto.person.id).one_or_none()
            if not person:
                return SignUpResponseDTO(error=True, msg=f"Person with id {id} found")

            # update only provided fields
            for field in ["first_name", "last_name", "middle_name", "title", "email", "phone", "sex"]:
                value = getattr(account_dto.person, field, None)
                if value is not None:
                    setattr(person, field, value)

            user = self.session.query(User).filter(User.id == account_dto.id).one_or_none()
            if not user:
                return SignUpResponseDTO(error=True, msg="User not found")

            if account_dto.password:
                user.password = get_password_hash(account_dto.password)

            self.session.commit()
            self.session.refresh(person)
            self.session.refresh(user)

            return SignUpResponseDTO(error=False, msg="User successfully update")  # or return {"person": person, "user": user}

        except Exception:
            self.session.rollback()
            raise

    def get_user_by_id(self, user_id: int) -> UserDTO | None:
        user = self.session.query(User).filter(User.id == user_id).one_or_none()
        if user is None:
            return None
        return UserDTO.from_orm(user)


    def get_user(self, username: str):

        user = self.query.filter(or_(User.username == username, Person.email == username)).first()
        user_dict = None
        if user:
            user_dict = UserDTO(
                id=user.id,
                title=user.title,
                username=user.email,
                first_name=user.first_name,
                last_name=user.last_name,

                status=AccountStatus.Active,
                person_id=user.person_id,
                password=user.password,
                created_at=user.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                roles=self.get_user_roles(user.id),
                privileges=self.get_user_privilege(user.id)
            )

        return user_dict
        # return None

    def get_usr_by_id(self, user_id: int):

        user = self.query.filter(User.id == user_id).first()
        user_dict = None
        if user:
            user_dict = UserDTO(
                id=user.id,
                username=user.username,
                title=user.title,
                first_name=user.first_name,
                last_name=user.last_name,
                status=AccountStatus.Active,
                created_at=user.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                person_id=user.person_id,
                password=user.password,
                roles=self.get_user_roles(user.id),
                privileges=self.get_user_privilege(user.id)
            )

        return user_dict
        # return None


    def get_user_roles(self, user_id) -> List[int]:
        groups = self.session.query(UserGroupMember).filter(UserGroupMember.user_id == user_id).all()
        roles = []
        for group in groups:
            roles.append(
                group.id
            )
        return roles

    def get_user_privilege(self, user_id) -> List:
        cols = [
            UserGroupPrivilege.can_write,
            UserGroupPrivilege.can_execute,
            UserGroupPrivilege.can_read,
            UserGroupPrivilege.privilege_id,
            UserGroupPrivilege.group_id,
            UserGroupPrivilege.id,
        ]

        group_privileges = self.session.query(*cols).select_from(UserGroupPrivilege) \
            .join(UserGroupMember, UserGroupMember.group_id == UserGroupPrivilege.group_id) \
            .filter(UserGroupMember.user_id == user_id).all()

        privileges = []
        for group_privileges in group_privileges:
            privileges.append(
                PrivilegeDTO(
                    id=group_privileges.privilege_id,
                    can_execute=group_privileges.can_execute,
                    can_read=group_privileges.can_read,
                    can_write=group_privileges.can_write,
                    privilege_id=group_privileges.privilege_id,
                    group_id=group_privileges.group_id
                )
            )

        return privileges

    def update_user(self, account_dto: AccountDTO):
        user = self.session.query(User) \
            .filter(User.status != AccountStatus.Deleted) \
            .filter(User.id == account_dto.id).first()

        if user is None:
            return None

        try:
            account_data = account_dto.dict(exclude_unset=True)
            user_fields = {'username', 'password', 'status', 'person_id'}
            for key, value in account_data.items():
                if key not in user_fields:
                    continue
                if key == 'password':
                    if value is None:
                        continue
                    # If the password is not a hash, hash it
                    value = get_password_hash(value) if not is_bcrypt_hash(value) else value
                setattr(user, key, value)

            if account_dto.person is not None:
                person_id = account_dto.person.id or user.person_id
                person = self.session.query(Person).filter(Person.id == person_id).one_or_none()
                if person is None:
                    self.session.rollback()
                    return None

                person_data = account_dto.person.dict(exclude_unset=True)
                for key, value in person_data.items():
                    if key in {'id', 'organization_people'}:
                        continue
                    setattr(person, key, value)

            self.session.commit()
            self.session.refresh(user)
        except Exception:
            self.session.rollback()
            raise

        return {
            'username': user.username
        }

    def get_all_users(self, branch_id: int, limit: int = 20, skip: int = 0):
        query = self.query.filter(
            User.status != AccountStatus.Deleted,
            User.id.in_(
                self.session.query(BusinessUser.user_id).filter(
                    BusinessUser.business_branch_id == branch_id
                )
            ),
        )
        users_query = query.offset(skip).limit(limit).all()
        users = []
        for user in users_query:
            users.append(
                {
                    'id': user.id,
                    'username': user.username,
                    'first_name': user.first_name,
                    'last_name': user.last_name,
                    'status': user.status,
                    'created_at': user.created_at
                }
            )
        return {
            'data': users,
            'total': query.count()
        }

    def authenticate_user(self, usr: str, password: str):
        user = self.get_user(usr)

        if not user:
            return False
        if not verify_password(password, user.password):
            return False

        return user

    def reset_password(self) -> bool:
        return True

    def get_role_privileges_by_role_id(self, role_id):
        return self.session.query(PrivilegeListing).filter(PrivilegeListing.role_id == role_id).all()

    def get_all_roles(self):
        roles = self.session.query(Roles).all()

        roles_and_privileges = []
        for role in roles:
            roles_and_privileges.append({
                'id': role.id,
                'role_name': role.role_name,
                'role_type': role.role_type,
                'privileges': self.get_role_privileges_by_role_id(role.id)
            })
        return roles_and_privileges

    def add_user_group(self, group: UserGroupDTO):
        user_group = UserGroup(
            group_name=group.group_name,
            group_desc=group.group_desc
        )
        self.session.add(user_group)
        self.session.commit()
        self.session.refresh(user_group)
        self.add_group_privilege(group.privileges, user_group.id)

        return user_group

    def add_group_privilege(self, privileges: List[PrivilegeDTO], group_id: int):
        all_privileges = []
        for privilege in privileges:
            new_privilege = UserGroupPrivilege(
                group_id=group_id,
                privilege_id=privilege.privilege_id,
                can_read=privilege.can_read,
                can_write=privilege.can_write,
                can_execute=privilege.can_execute
            )
            self.session.add(
                new_privilege
            )
            self.session.commit()
            self.session.refresh(new_privilege)
            all_privileges.append(
                new_privilege.__dict__
            )
        return all_privileges

    def get_privilege_by_group_id(self, group_id: int):
        cols = [
            UserGroupPrivilege.id,
            PrivilegeListing.privilege,
            UserGroupPrivilege.group_id,
            UserGroupPrivilege.privilege_id,
            Roles.role_name,
            UserGroupPrivilege.can_write,
            UserGroupPrivilege.can_read,
            UserGroupPrivilege.can_execute,
        ]
        # return self.session.query(UserGroupPrivilege).filter(UserGroupPrivilege.group_id == group_id).all()
        privileges = self.session.query(*cols).select_from(UserGroupPrivilege) \
            .join(PrivilegeListing, PrivilegeListing.id == UserGroupPrivilege.privilege_id) \
            .join(Roles, Roles.id == PrivilegeListing.role_id) \
            .filter(UserGroupPrivilege.group_id == group_id).all()

        response = []
        for privilege in privileges:
            response.append({
                'id': privilege.id,
                'privilege': privilege.privilege,
                'role': privilege.role_name,
                'can_write': privilege.can_write,
                'can_read': privilege.can_read,
                'can_execute': privilege.can_execute,
                'group_id': privilege.group_id,
            })
        return response

    def add_user_to_group(self, group_member: UserGroupMemberDTO):
        group_membership = UserGroupMember(
            user_id=group_member.user_id,
            group_id=group_member.group_id

        )
        self.session.add(group_membership)
        self.session.commit()
        self.session.refresh(group_membership)
        return group_membership

    def remove_user_from_group(self, user_id: int, group_id: int):
        members = self.session.query(UserGroupMember) \
            .filter(and_(UserGroupMember.group_id == group_id, UserGroupMember.user_id == user_id)).all()
        for member in members:
            self.session.delete(member)
        self.session.commit()
        return True

    def get_all_groups(self, branch_id: int, skip: int = 0, limit: int = 20) -> List[UserGroup]:
        groups = self.session.query(UserGroup).filter(UserGroup.branch_id == branch_id)
        group_count = groups.count()
        group_page = groups.offset(skip).limit(limit).all()

        groups_with_privileges = []
        for group in group_page:
            groups_with_privileges.append({
                'id': group.id,
                'group_name': group.group_name,
                'group_desc': group.group_desc,
                'created_at': group.created_at,
                'privileges': self.get_privilege_by_group_id(group.id)
            })

        return {
            'data': groups_with_privileges,
            'total': group_count
        }

    def get_all_user_groups(self, user_id: int):
        members = self.session.query(UserGroupMember) \
            .filter(UserGroupMember.user_id == user_id).all()

        my_groups = []
        for member in members:
            my_groups.append(member)
        return my_groups
