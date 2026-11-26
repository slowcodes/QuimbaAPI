from datetime import datetime
from typing import Optional

from pydantic import BaseModel

from models.bloodbank import (
    BloodGroup,
    DonationStatus,
    DonationType,
    RhFactor,
    UnitStatus,
    UrgencyLevel,
)


class DashboardMetricsDTO(BaseModel):
    total_units: int
    total_units_change_percent: float
    pending_requests: int
    urgent_requests: int
    registered_donors: int
    registered_donors_change_percent: float
    expiring_units: int


class InventoryGroupDTO(BaseModel):
    blood_group: BloodGroup
    rh_factor: RhFactor
    units: int


class DashboardInventoryDTO(BaseModel):
    total_units: int
    available_units: int
    reserved_units: int
    available_percent: float
    reserved_percent: float
    groups: list[InventoryGroupDTO]


class DailyDonationActivityDTO(BaseModel):
    date: str
    day_label: str
    units: float


class DonationActivityDTO(BaseModel):
    units_collected: float
    change_percent: float
    daily: list[DailyDonationActivityDTO]


class DashboardRequestDTO(BaseModel):
    id: int
    blood_group: BloodGroup
    rh_factor: RhFactor
    urgency_level: UrgencyLevel
    status: DonationStatus
    requested_at: datetime
    needed_by: datetime
    clinical_indication: Optional[str]


class RequestQueueItemDTO(BaseModel):
    request: DashboardRequestDTO
    facility: Optional[str]
    component: Optional[str]
    units: int
    received_at: datetime
    received_label: str


class DashboardUnitDTO(BaseModel):
    id: int
    blood_group: BloodGroup
    rh_factor: RhFactor
    volume_ml: int
    status: UnitStatus
    collected_at: datetime
    expires_at: datetime
    donation_id: Optional[int]
    component_type_id: Optional[int]
    bank_id: Optional[int]


class ExpiringUnitDTO(BaseModel):
    unit: DashboardUnitDTO
    component: Optional[str]
    days_until_expiry: int


class DashboardDonationDTO(BaseModel):
    id: int
    appointment_id: Optional[int]
    donor_id: Optional[int]
    donation_type: DonationType
    status: DonationStatus
    collected_at: datetime
    volume_ml: int
    drive_id: Optional[int]
    bag_lot_number: str
    adverse_reaction: Optional[bool]
    reaction_notes: Optional[str]
    is_deleted: bool


class DashboardDonorDTO(BaseModel):
    id: int
    display_name: str


class RecentDonationDTO(BaseModel):
    donation: DashboardDonationDTO
    donor: Optional[DashboardDonorDTO]
    blood_group_label: Optional[str]


class BloodBankDashboardDTO(BaseModel):
    period: str
    period_start: datetime
    period_end: datetime
    last_updated_at: datetime
    metrics: DashboardMetricsDTO
    inventory: DashboardInventoryDTO
    donation_activity: DonationActivityDTO
    request_queue: list[RequestQueueItemDTO]
    expiring_units: list[ExpiringUnitDTO]
    recent_donations: list[RecentDonationDTO]
