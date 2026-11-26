import enum

from sqlalchemy import (
    Integer,
    Column,
    String,
    ForeignKey,
    Enum as SqlEnum,
    DateTime,
    Boolean,
    Text,
    Numeric,
    Index,
)
from sqlalchemy.orm import relationship

from db import Base
from models.mixins import SoftDeleteMixin


class Bank(Base, SoftDeleteMixin):
    __tablename__ = "blood_bank"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    location_description = Column(String(200))
    business_branch_id = Column(Integer, ForeignKey("business_branch.id", ondelete="cascade"))
    equipment_type = Column(String(100))
    min_temp_c = Column(Integer, nullable=False)
    max_temp_c = Column(Integer, nullable=False)
    capacity_units = Column(Integer, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)

    branch = relationship("BusinessBranch", back_populates="blood_banks", uselist=False)
    blood_units = relationship("BloodUnit", back_populates="bank", uselist=True)
    temperature_logs = relationship("TemperatureLog", back_populates="location", uselist=True)
    donation_drives = relationship("DonationDrive", back_populates="branch", uselist=True)
    outgoing_transfers = relationship("StockTransfer", foreign_keys="[StockTransfer.from_facility_id]", back_populates="from_facility", uselist=True)
    incoming_transfers = relationship("StockTransfer", foreign_keys="[StockTransfer.to_facility_id]", back_populates="to_facility", uselist=True)


class TemperatureLog(Base):
    __tablename__ = "blood_bank_temperature_logs"

    log_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    location_id = Column(Integer, ForeignKey("blood_bank.id", ondelete="cascade"))
    recorded_at = Column(DateTime, nullable=False)
    temperature_c = Column(Numeric(4, 1), nullable=False)
    is_excursion = Column(Boolean, nullable=False)
    recorded_by = Column(Integer, ForeignKey("users.id", ondelete="cascade"), nullable=False)

    location = relationship("Bank", back_populates="temperature_logs", uselist=False)
    user = relationship("User", back_populates="temperature_logs", uselist=False)


class BloodGroup(str, enum.Enum):
    A = "A"
    B = "B"
    AB = "AB"
    O = "O"


class RhFactor(str, enum.Enum):
    POS = "POS"
    NEG = "NEG"


class DonorStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    TEMP_DEFERRED = "TEMP_DEFERRED"
    PERM_DEFERRED = "PERM_DEFERRED"
    INACTIVE = "INACTIVE"


class DonationType(str, enum.Enum):
    WHOLE_BLOOD = "WHOLE_BLOOD"
    PLATELETS_APHERESIS = "PLATELETS_APHERESIS"
    PLASMA_APHERESIS = "PLASMA_APHERESIS"
    DOUBLE_RED_CELLS = "DOUBLE_RED_CELLS"


class DonationStatus(str, enum.Enum):
    STARTED = "STARTED"
    COMPLETED = "COMPLETED"
    ABORTED = "ABORTED"
    DISCARDED = "DISCARDED"


class UnitStatus(str, enum.Enum):
    QUARANTINE = "QUARANTINE"
    AVAILABLE = "AVAILABLE"
    RESERVED = "RESERVED"
    ISSUED = "ISSUED"
    TRANSFUSED = "TRANSFUSED"
    EXPIRED = "EXPIRED"
    DISCARDED = "DISCARDED"
    RETURNED = "RETURNED"


class UrgencyLevel(str, enum.Enum):
    ROUTINE = "ROUTINE"
    URGENT = "URGENT"
    EMERGENCY = "EMERGENCY"


class Donors(Base, SoftDeleteMixin):
    __tablename__ = "blood_bank_donors"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    client_id = Column(Integer, ForeignKey("client.id", ondelete="cascade"))
    blood_group = Column(SqlEnum(BloodGroup), nullable=False)
    rh_factor = Column(SqlEnum(RhFactor), nullable=False)
    status = Column(SqlEnum(DonationStatus), nullable=False)
    verified_bg_rh = Column(String(10), nullable=True)

    client = relationship("Client", back_populates="donor_profiles")
    donations = relationship(
        "Donations",
        secondary="bloodbank_appointments",
        primaryjoin="Donors.id == Appointment.donor_id",
        secondaryjoin="Appointment.appointment_id == Donations.appointment_id",
        viewonly=True,
    )
    crossmatches = relationship("Crossmatch", back_populates="donor", uselist=True)
    screenings = relationship("DonorScreening", back_populates="donor", uselist=True)
    appointments = relationship("Appointment", back_populates="donor", uselist=True)


class BloodRequest(Base, SoftDeleteMixin):
    __tablename__ = "blood_bank_request"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    client_id = Column(Integer, ForeignKey("client.id", ondelete="cascade"))
    blood_group = Column(SqlEnum(BloodGroup), nullable=False)
    rh_factor = Column(SqlEnum(RhFactor), nullable=False)
    requested_by = Column(Integer, ForeignKey("users.id", ondelete="cascade"))
    urgency_level = Column(SqlEnum(UrgencyLevel), nullable=False)
    status = Column(SqlEnum(DonationStatus), nullable=False)
    clinical_indication = Column(String(200), nullable=True)
    requested_at = Column(DateTime, nullable=False)
    needed_by = Column(DateTime, nullable=False)

    client = relationship("Client", back_populates="blood_requests", uselist=False)
    requested_by_user = relationship("User", back_populates="blood_requests", uselist=False)
    items = relationship("BloodRequestItem", back_populates="request", uselist=True)
    issues = relationship("Issue", back_populates="request", uselist=True)
    crossmatches = relationship("Crossmatch", back_populates="request", uselist=True)


class BloodRequestItem(Base):
    __tablename__ = "blood_request_items"

    item_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    request_id = Column(Integer, ForeignKey("blood_bank_request.id", ondelete="cascade"))
    component_type_id = Column(Integer, ForeignKey("blood_bank_component_types.component_type_id", ondelete="cascade"))
    abo_group = Column(SqlEnum(BloodGroup), nullable=False)
    rh_factor = Column(SqlEnum(RhFactor), nullable=False)
    quantity = Column(Integer, nullable=False)
    require_irradiated = Column(Boolean, nullable=False)
    require_leukoreduced = Column(Boolean, nullable=False)
    require_cmv_negative = Column(Boolean, nullable=False)

    request = relationship("BloodRequest", back_populates="items", uselist=False)
    component_type  = relationship("ComponentType", back_populates="request_items", uselist=False)


class Donations(Base, SoftDeleteMixin):
    __tablename__ = "blood_bank_donation"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    appointment_id = Column(
        Integer,
        ForeignKey(
            "bloodbank_appointments.appointment_id",
            name="fk_blood_bank_donation_appointment_id_bloodbank_appointments",
            ondelete="cascade",
        ),
    )
    donation_type = Column(SqlEnum(DonationType), nullable=False)
    status = Column(SqlEnum(DonationStatus), nullable=False)
    collected_at = Column(DateTime, nullable=False)
    volume_ml = Column(Integer, nullable=False)
    drive_id = Column(
        Integer,
        ForeignKey(
            "blood_bank_donation_drives.drive_id",
            name="fk_blood_bank_donation_drive_id_blood_bank_donation_drives",
            ondelete="cascade",
        ),
        nullable=True,
    )
    collected_by = Column(Integer, ForeignKey("users.id", ondelete="cascade"), nullable=False)
    bag_lot_number = Column(String(50), nullable=False, unique=True)
    adverse_reaction = Column(Boolean, nullable=True)
    reaction_notes = Column(String(200), nullable=True)

    appointment = relationship("Appointment", back_populates="donations", uselist=False)
    blood_units = relationship("BloodUnit", back_populates="donation", uselist=True)
    drive = relationship("DonationDrive", back_populates="donations", uselist=False)
    collector = relationship("User", back_populates="blood_donations", uselist=False)


class BloodUnit(Base, SoftDeleteMixin):
    __tablename__ = "blood_bank_unit"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    blood_group = Column(SqlEnum(BloodGroup), nullable=False)
    rh_factor = Column(SqlEnum(RhFactor), nullable=False)
    volume_ml = Column(Integer, nullable=False)
    status = Column(SqlEnum(UnitStatus), nullable=False)
    collected_at = Column(DateTime, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    donation_id = Column(Integer, ForeignKey("blood_bank_donation.id", ondelete="cascade"))
    component_type_id = Column(Integer, ForeignKey("blood_bank_component_types.component_type_id", ondelete="cascade"))
    bank_id = Column(Integer, ForeignKey("blood_bank.id", ondelete="cascade"))

    donation = relationship("Donations", back_populates="blood_units")
    component = relationship("ComponentType", back_populates="blood_units", uselist=False)
    bank = relationship("Bank", back_populates="blood_units", uselist=False)
    issue_item = relationship("IssueItem", back_populates="unit", uselist=False)
    transfer_item = relationship("StockTransferItem", back_populates="unit", uselist=False)
    crossmatches = relationship("Crossmatch", back_populates="blood_unit", uselist=False)


class ComponentType(Base):
    __tablename__ = "blood_bank_component_types"

    component_type_id =Column(Integer, primary_key=True, index=True, autoincrement=True)
    code = Column(String(50), nullable=False, unique=True)
    name = Column(String(100), nullable=False)
    shelf_life_days = Column(Integer, nullable=False)
    storage_temp_min_c = Column(Integer, nullable=False)
    storage_temp_max_c = Column(Integer, nullable=False)
    default_volume_ml  = Column(Integer, nullable=False)
    product_id = Column(Integer, ForeignKey("product.id", ondelete="cascade"))

    product = relationship("Product", back_populates="blood_bank_component_types", uselist=False)
    blood_units = relationship("BloodUnit", back_populates="component", uselist=True)
    request_items = relationship("BloodRequestItem", back_populates="component_type", uselist=True)


class Crossmatch(Base, SoftDeleteMixin):
    __tablename__ = "blood_bank_crossmatch"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    request_id = Column(Integer, ForeignKey("blood_bank_request.id", ondelete="cascade"))
    donor_id = Column(Integer, ForeignKey("blood_bank_donors.id", ondelete="cascade"))
    recipient_id = Column(Integer, ForeignKey("client.id", ondelete="cascade"))
    unit_id = Column(Integer, ForeignKey("blood_bank_unit.id", ondelete="cascade"))
    performed_at = Column(DateTime, nullable=False)
    method = Column(String(200), nullable=False)
    note = Column(String(200), nullable=True)
    is_compatible = Column(Boolean, nullable=False)
    performed_by = Column(Integer, ForeignKey("users.id", ondelete="cascade"))

    request = relationship("BloodRequest", back_populates="crossmatches", uselist=False)
    donor = relationship("Donors", back_populates="crossmatches", uselist=False)
    recipient = relationship("Client", back_populates="crossmatches", uselist=False)
    blood_unit = relationship("BloodUnit", back_populates="crossmatches", uselist=False)
    performed_by_user = relationship("User", uselist=False)


class DonorScreening(Base, SoftDeleteMixin):
    __tablename__ = "blood_bank_donor_screenings"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    donor_id = Column(Integer, ForeignKey("blood_bank_donors.id", ondelete="cascade"))
    screening_date = Column(DateTime, nullable=False)
    appointment_id = Column(Integer, ForeignKey("bloodbank_appointments.appointment_id", ondelete="cascade"))
    screened_by = Column(Integer, ForeignKey("users.id", ondelete="cascade"))
    screened_at = Column(DateTime, nullable=False)
    is_eligible = Column(Boolean, nullable=False)
    ineligible_reason = Column(String(200), nullable=True)
    vitals_checked = Column(Boolean, nullable=False)
    test_booking_id = Column(Integer, ForeignKey("service_booking.id", ondelete="cascade"), nullable=True)

    test_booking = relationship("ServiceBooking", back_populates="screenings", uselist=False)
    donor = relationship("Donors", back_populates="screenings", uselist=False)
    screened_by_user = relationship("User", back_populates="donor_screenings", uselist=False)
    appointment = relationship("Appointment", back_populates="screening", uselist=False)


class DonationDrive(Base):
    __tablename__ = "blood_bank_donation_drives"

    drive_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    branch_id = Column(Integer, ForeignKey("blood_bank.id", ondelete="cascade"))
    name = Column(String(100), nullable=False)
    location = Column(String(200), nullable=False)
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)
    target_units = Column(Integer, nullable=True)
    notes = Column(Text, nullable=True)

    branch = relationship("Bank", back_populates="donation_drives", uselist=False)
    appointments = relationship("Appointment", back_populates="drive", uselist=True)
    donations = relationship("Donations", back_populates="drive", uselist=True)


class Appointment(Base):
    __tablename__ = "bloodbank_appointments"

    appointment_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    donor_id = Column(Integer, ForeignKey("blood_bank_donors.id", ondelete="cascade"))
    branch_id = Column(
        Integer,
        ForeignKey(
            "business_branch.id",
            name="fk_bloodbank_appointments_branch_id_business_branch",
            ondelete="cascade",
        ),
    )
    drive_id = Column(
        Integer,
        ForeignKey("blood_bank_donation_drives.drive_id", ondelete="cascade"),
        nullable=True,
    )
    scheduled_at = Column(DateTime, nullable=False)
    donation_type = Column(SqlEnum(DonationType), nullable=False)
    status = Column(
        SqlEnum(DonationStatus),
        nullable=False,
        default=DonationStatus.STARTED,
    )
    created_at = Column(DateTime, nullable=False)

    donor = relationship("Donors", back_populates="appointments", uselist=False)
    branch = relationship("BusinessBranch", back_populates="appointments", uselist=False)
    drive = relationship("DonationDrive", back_populates="appointments", uselist=False)
    screening = relationship("DonorScreening", back_populates="appointment", uselist=False)
    donations = relationship("Donations", back_populates="appointment", uselist=True)


class Issue(Base):
    __tablename__ = "blood_bank_issues"

    issue_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    request_id = Column(Integer, ForeignKey("blood_bank_request.id", ondelete="cascade"))
    issued_by = Column(Integer, ForeignKey("users.id", ondelete="cascade"))
    issued_at = Column(DateTime, nullable=False)
    received_by = Column(String(100), nullable=True)
    transport_temp_c = Column(Numeric(4, 1), nullable=True)
    notes = Column(Text, nullable=True)

    request = relationship("BloodRequest", back_populates="issues")
    items = relationship("IssueItem", back_populates="issue", cascade="all, delete-orphan")
    user_issued_by = relationship("User", foreign_keys=[issued_by], uselist=False)

class IssueItem(Base):
    __tablename__ = "blood_bank_issue_items"

    issue_item_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    issue_id = Column(Integer, ForeignKey("blood_bank_issues.issue_id", ondelete="cascade"))
    unit_id = Column(Integer, ForeignKey("blood_bank_unit.id", ondelete="cascade"))
    returned_at = Column(DateTime, nullable=True)
    return_reason = Column(String(200), nullable=True)

    issue=relationship("Issue", back_populates="items", uselist=False)
    unit=relationship("BloodUnit", back_populates="issue_item", uselist=False)
    transfusion=relationship("Transfusion", back_populates="issue_item", uselist=False)


# ---------------------------------------------------------------------
# 9. Transfusion & hemovigilance
# ---------------------------------------------------------------------
class Transfusion(Base):
    __tablename__ = "blood_bank_transfusions"

    transfusion_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    issue_item_id = Column(Integer, ForeignKey("blood_bank_issue_items.issue_item_id", ondelete="cascade"))
    patient_id = Column(Integer, ForeignKey("client.id", ondelete="cascade"))
    started_at = Column(DateTime, nullable=False)
    ended_at = Column(DateTime, nullable=False)
    administered_by = Column(Integer, ForeignKey("users.id", ondelete="cascade"))
    outcome_notes = Column(Text, nullable=True)

    issue_item = relationship("IssueItem", back_populates="transfusion", uselist=False)
    patient = relationship("Client", back_populates="transfusions", uselist=False)
    reactions = relationship("TransfusionReaction", back_populates="transfusion", cascade="all, delete-orphan")


class TransfusionReaction(Base):
    __tablename__ = "blood_bank_transfusion_reactions"

    reaction_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    transfusion_id = Column(Integer, ForeignKey("blood_bank_transfusions.transfusion_id", ondelete="cascade"))
    reaction_type = Column(String(100), nullable=False)
    severity = Column(String(50), nullable=False)
    reported_at = Column(DateTime, nullable=False)
    reported_by = Column(Integer, ForeignKey("users.id", ondelete="cascade"))
    description = Column(Text, nullable=True)
    investigation_notes = Column(Text, nullable=True)
    is_closed = Column(Boolean, nullable=False, default=False)

    transfusion = relationship("Transfusion", back_populates="reactions")

# ---------------------------------------------------------------------
# 10. Inter-facility transfers
# ---------------------------------------------------------------------
class StockTransfer(Base):
    __tablename__ = "blood_bank_stock_transfers"

    transfer_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    from_facility_id = Column(Integer, ForeignKey("blood_bank.id", ondelete="cascade"))
    to_facility_id = Column(Integer, ForeignKey("blood_bank.id", ondelete="cascade"))
    initiated_by = Column(Integer, ForeignKey("users.id", ondelete="cascade"))
    initiated_at = Column(DateTime, nullable=False)
    status = Column(String(20), nullable=False)
    received_at = Column(DateTime, nullable=True)
    received_by = Column(Integer, ForeignKey("users.id", ondelete="cascade"), nullable=True)

    from_facility = relationship("Bank", foreign_keys=[from_facility_id], back_populates="outgoing_transfers", uselist=False)
    to_facility = relationship("Bank", foreign_keys=[to_facility_id], back_populates="incoming_transfers", uselist=False)
    items = relationship("StockTransferItem", back_populates="transfer", cascade="all, delete-orphan")


class StockTransferItem(Base):
    __tablename__ = "blood_bank_stock_transfer_items"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    transfer_id = Column(Integer, ForeignKey("blood_bank_stock_transfers.transfer_id", ondelete="cascade"), primary_key=True)
    unit_id = Column(Integer, ForeignKey("blood_bank_unit.id", ondelete="cascade"), primary_key=True)

    transfer=relationship("StockTransfer", back_populates="items", uselist=False)
    unit=relationship("BloodUnit", back_populates="transfer_item", uselist=False)


# ---------------------------------------------------------------------
# 11. Audit & notifications
# ---------------------------------------------------------------------
class AuditLog(Base):
    __tablename__ = "blood_bank_audit_log"

    audit_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    staff_id = Column(Integer, ForeignKey("users.id", ondelete="cascade"))
    action = Column(String(100), nullable=False)
    table_name = Column(String(100), nullable=False)
    record_id = Column(Integer, nullable=False)
    old_values = Column(Text, nullable=True)
    new_values = Column(Text, nullable=True)
    ip_address = Column(String(45), nullable=True)  # IPv6 max length is 45 characters
    user_agent = Column(String(200), nullable=True)
    created_at  = Column(DateTime, nullable=False)


Index(
    "ix_blood_bank_unit_dashboard",
    BloodUnit.bank_id,
    BloodUnit.status,
    BloodUnit.expires_at,
    BloodUnit.is_deleted,
)
Index(
    "ix_blood_bank_request_dashboard",
    BloodRequest.status,
    BloodRequest.urgency_level,
    BloodRequest.requested_at,
    BloodRequest.is_deleted,
)
Index(
    "ix_blood_bank_donation_dashboard",
    Donations.status,
    Donations.collected_at,
    Donations.is_deleted,
)
Index(
    "ix_blood_bank_donors_dashboard",
    Donors.status,
    Donors.is_deleted,
)
