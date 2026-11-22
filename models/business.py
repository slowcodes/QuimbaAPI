from enum import Enum

from sqlalchemy import Integer, Column, String, ForeignKey, Enum as SqlEnum
from sqlalchemy.orm import relationship

from db import Base
from models.consultation import SoftDeleteMixin


class Business(Base, SoftDeleteMixin):
    __tablename__ = "business_registry"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    business_name = Column(String(100), nullable=False)
    rc_number = Column(String(15), nullable=False)

    branches = relationship("BusinessBranch", back_populates="business", uselist=True)
    conf_settings = relationship("ConfSetting", back_populates="business", uselist=True)


class BranchType(str, Enum):
    HeadOffice = "HeadOffice"
    BranchOffice = "BranchOffice"


class AppModules(str, Enum):
    Accounting = "Accounting"
    Consultation = "Consultation"
    Pharmacy = "Pharmacy"
    Laboratory = "Laboratory"
    Store = "Store"


class TenantModules(Base, SoftDeleteMixin):
    __tablename__ = "tenant_module"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    app_module = Column(SqlEnum(AppModules), nullable=False)
    business_branch_id = Column(Integer, ForeignKey("business_branch.id", ondelete="cascade"), nullable=False)


class BusinessBranch(Base, SoftDeleteMixin):
    __tablename__ = "business_branch"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    business_id = Column(Integer, ForeignKey('business_registry.id'), nullable=False)
    branch_type = Column(SqlEnum(BranchType), nullable=False, default=BranchType.BranchOffice)
    address = Column(String(100), nullable=True)
    lga_id = Column(Integer, ForeignKey("lga.id", ondelete="cascade"), nullable=True)
    phone = Column(String(15), nullable=True)
    email = Column(String(100), nullable=True)

    business = relationship("Business", back_populates="branches", uselist=False)
    business_users = relationship("BusinessUser", back_populates="business_branch", uselist=True)
    transactions = relationship("Transaction", back_populates="branch", uselist=True)
    products = relationship("Product", back_populates="business_branch", uselist=True)
    bundles = relationship("Bundles", back_populates="branch", uselist=True)
    pharmacy = relationship("Pharmacy", back_populates="branch", uselist=True)
    organization = relationship("Organization", back_populates="branch", uselist=False)
    groups = relationship("UserGroup", back_populates="branch", uselist=True)
    blood_banks = relationship("Bank", back_populates="branch", uselist=True)
    appointments = relationship("Appointment", back_populates="branch", uselist=True)
