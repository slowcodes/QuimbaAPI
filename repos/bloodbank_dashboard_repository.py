from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException, status
from sqlalchemy import and_, case, func, or_
from sqlalchemy.orm import Session, joinedload, selectinload

from models.auth import BusinessUser
from models.bloodbank import (
    Appointment,
    Bank,
    BloodGroup,
    BloodRequest,
    BloodRequestItem,
    BloodUnit,
    DonationStatus,
    Donations,
    Donors,
    RhFactor,
    UnitStatus,
    UrgencyLevel,
)
from models.business import BusinessBranch
from models.client import BusinessClient, Client, OrganizationPeople, Person


INVENTORY_STATUSES = (
    UnitStatus.AVAILABLE,
    UnitStatus.RESERVED,
    UnitStatus.QUARANTINE,
    UnitStatus.RETURNED,
)
COLLECTED_DONATION_STATUSES = (
    DonationStatus.STARTED,
    DonationStatus.COMPLETED,
)


def _not_deleted(model):
    conditions = []
    if hasattr(model, "is_deleted"):
        conditions.append(
            or_(model.is_deleted.is_(False), model.is_deleted.is_(None))
        )
    if hasattr(model, "deleted_at"):
        conditions.append(model.deleted_at.is_(None))
    return and_(*conditions)


def _naive_utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def dashboard_period(
    period: str, timezone_name: str, now: datetime | None = None
) -> tuple[ZoneInfo, datetime, datetime, datetime, datetime]:
    try:
        zone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid timezone. Expected an IANA timezone.",
        ) from exc

    local_now = (now or datetime.now(timezone.utc)).astimezone(zone)
    today = local_now.date()
    if period == "today":
        local_start = today
        local_end = today + timedelta(days=1)
    elif period == "week":
        local_start = today - timedelta(days=today.weekday())
        local_end = local_start + timedelta(days=7)
    elif period == "month":
        local_start = today.replace(day=1)
        if local_start.month == 12:
            local_end = local_start.replace(year=local_start.year + 1, month=1)
        else:
            local_end = local_start.replace(month=local_start.month + 1)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid period. Expected today, week, or month.",
        )

    period_start = datetime.combine(local_start, time.min, tzinfo=zone).astimezone(
        timezone.utc
    )
    period_end = datetime.combine(local_end, time.min, tzinfo=zone).astimezone(
        timezone.utc
    )
    previous_start = period_start - (period_end - period_start)
    return zone, period_start, period_end, previous_start, period_start


def _percent_change(current: float, previous: float) -> float:
    if previous == 0:
        return 0.0 if current == 0 else 100.0
    return round(((current - previous) / previous) * 100, 1)


def _unit_count(volume_ml: int | float) -> float:
    # Dashboard collection units use the standard whole-blood bag volume.
    return round(volume_ml / 450, 1)


def _display_name(person: Person | None) -> str | None:
    if person is None or person.is_deleted or person.deleted_at is not None:
        return None
    return " ".join(
        name for name in (person.first_name, person.middle_name, person.last_name) if name
    )


def _received_label(requested_at: datetime, now: datetime) -> str:
    seconds = int((_aware_utc(now) - _aware_utc(requested_at)).total_seconds())
    if seconds < 0:
        minutes = max(1, round(-seconds / 60))
        return f"in {minutes} min"
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{seconds // 60} min ago"
    if seconds < 86400:
        return f"{seconds // 3600} hr ago"
    return f"{seconds // 86400} days ago"


class BloodBankDashboardRepository:
    def __init__(self, session: Session):
        self.session = session

    def _scope(self, user_id: int, bank_id: int | None) -> tuple[list[int], list[int]]:
        permitted_branches = (
            self.session.query(BusinessBranch.id)
            .join(
                BusinessUser,
                BusinessUser.business_branch_id == BusinessBranch.id,
            )
            .filter(
                BusinessUser.user_id == user_id,
                _not_deleted(BusinessBranch),
            )
            .distinct()
            .all()
        )
        permitted_branch_ids = [row[0] for row in permitted_branches]

        if bank_id is not None:
            bank = (
                self.session.query(Bank.id, Bank.business_branch_id)
                .filter(Bank.id == bank_id, _not_deleted(Bank))
                .one_or_none()
            )
            if bank is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Blood bank not found",
                )
            if bank.business_branch_id not in permitted_branch_ids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You cannot access this blood bank",
                )
            return [bank.id], [bank.business_branch_id]

        if not permitted_branch_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to a blood-bank branch",
            )
        banks = (
            self.session.query(Bank.id, Bank.business_branch_id)
            .filter(
                Bank.business_branch_id.in_(permitted_branch_ids),
                _not_deleted(Bank),
            )
            .all()
        )
        if not banks:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to a blood bank",
            )
        return [row.id for row in banks], sorted({row.business_branch_id for row in banks})

    def dashboard(
        self,
        user_id: int,
        bank_id: int | None,
        period: str,
        timezone_name: str,
        limit: int,
    ) -> dict:
        now = datetime.now(timezone.utc)
        zone, period_start, period_end, previous_start, previous_end = dashboard_period(
            period, timezone_name, now
        )
        bank_ids, branch_ids = self._scope(user_id, bank_id)
        db_start = _naive_utc(period_start)
        db_end = _naive_utc(period_end)
        db_previous_start = _naive_utc(previous_start)
        db_previous_end = _naive_utc(previous_end)
        now_utc = _naive_utc(now)
        today = now.astimezone(zone).date()
        expiry_start = _naive_utc(
            datetime.combine(today, time.min, tzinfo=zone).astimezone(timezone.utc)
        )
        expiry_end = _naive_utc(
            datetime.combine(
                today + timedelta(days=7), time.min, tzinfo=zone
            ).astimezone(timezone.utc)
        )

        stock_filter = (
            BloodUnit.bank_id.in_(bank_ids),
            BloodUnit.status.in_(INVENTORY_STATUSES),
            BloodUnit.expires_at > now_utc,
            _not_deleted(BloodUnit),
        )
        stock_rows = (
            self.session.query(BloodUnit.status, func.count(BloodUnit.id))
            .filter(*stock_filter)
            .group_by(BloodUnit.status)
            .all()
        )
        stock_by_status = {status_value: count for status_value, count in stock_rows}
        total_units = sum(stock_by_status.values())
        available_units = stock_by_status.get(UnitStatus.AVAILABLE, 0)
        reserved_units = stock_by_status.get(UnitStatus.RESERVED, 0)

        groups = (
            self.session.query(
                BloodUnit.blood_group,
                BloodUnit.rh_factor,
                func.count(BloodUnit.id),
            )
            .filter(*stock_filter)
            .group_by(BloodUnit.blood_group, BloodUnit.rh_factor)
            .all()
        )
        group_order = {group: index for index, group in enumerate(
            (BloodGroup.A, BloodGroup.B, BloodGroup.AB, BloodGroup.O)
        )}
        rh_order = {RhFactor.POS: 0, RhFactor.NEG: 1}
        groups.sort(key=lambda row: (group_order[row[0]], rh_order[row[1]]))

        period_unit_count, previous_unit_count = (
            self.session.query(
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    BloodUnit.collected_at >= db_start,
                                    BloodUnit.collected_at < db_end,
                                ),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    BloodUnit.collected_at >= db_previous_start,
                                    BloodUnit.collected_at < db_previous_end,
                                ),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
            )
            .filter(*stock_filter)
            .one()
        )

        expiring_count = (
            self.session.query(func.count(BloodUnit.id))
            .filter(
                *stock_filter,
                BloodUnit.expires_at >= expiry_start,
                BloodUnit.expires_at < expiry_end,
            )
            .scalar()
            or 0
        )
        expiring_records = (
            self.session.query(BloodUnit)
            .options(joinedload(BloodUnit.component))
            .filter(
                *stock_filter,
                BloodUnit.expires_at >= expiry_start,
                BloodUnit.expires_at < expiry_end,
            )
            .order_by(BloodUnit.expires_at.asc(), BloodUnit.id.asc())
            .limit(min(limit, 100))
            .all()
        )

        client_in_branches = (
            self.session.query(BusinessClient.id)
            .filter(
                BusinessClient.client_id == BloodRequest.client_id,
                BusinessClient.business_branch_id.in_(branch_ids),
                _not_deleted(BusinessClient),
            )
            .exists()
        )
        active_requests = (
            BloodRequest.status == DonationStatus.STARTED,
            _not_deleted(BloodRequest),
            client_in_branches,
        )
        pending_requests = (
            self.session.query(func.count(BloodRequest.id))
            .filter(*active_requests)
            .scalar()
            or 0
        )
        urgent_requests = (
            self.session.query(func.count(BloodRequest.id))
            .filter(
                *active_requests,
                BloodRequest.urgency_level.in_(
                    (UrgencyLevel.URGENT, UrgencyLevel.EMERGENCY)
                ),
            )
            .scalar()
            or 0
        )
        urgency_order = case(
            (BloodRequest.urgency_level == UrgencyLevel.EMERGENCY, 0),
            (BloodRequest.urgency_level == UrgencyLevel.URGENT, 1),
            else_=2,
        )
        requests = (
            self.session.query(BloodRequest)
            .options(
                joinedload(BloodRequest.client).joinedload(Client.person),
                joinedload(BloodRequest.client)
                .joinedload(Client.person)
                .selectinload(Person.organization_people)
                .joinedload(OrganizationPeople.organization),
                selectinload(BloodRequest.items).joinedload(
                    BloodRequestItem.component_type
                ),
            )
            .filter(*active_requests)
            .order_by(urgency_order, BloodRequest.requested_at.asc(), BloodRequest.id.asc())
            .limit(limit)
            .all()
        )

        registered_donors = self._count_donors(branch_ids)
        period_donors = self._count_donors(
            branch_ids, db_start, db_end
        )
        previous_donors = self._count_donors(
            branch_ids, db_previous_start, db_previous_end
        )

        donation_window = and_(
            Donations.collected_at >= db_start,
            Donations.collected_at < db_end,
        )
        previous_donation_window = and_(
            Donations.collected_at >= db_previous_start,
            Donations.collected_at < db_previous_end,
        )
        daily_columns = []
        local_day = period_start.astimezone(zone).date()
        final_day = period_end.astimezone(zone).date()
        chart_days = []
        while local_day < final_day:
            day_start = _naive_utc(
                datetime.combine(local_day, time.min, tzinfo=zone).astimezone(
                    timezone.utc
                )
            )
            day_end = _naive_utc(
                datetime.combine(
                    local_day + timedelta(days=1), time.min, tzinfo=zone
                ).astimezone(timezone.utc)
            )
            daily_columns.append(
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    Donations.collected_at >= day_start,
                                    Donations.collected_at < day_end,
                                ),
                                Donations.volume_ml,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                )
            )
            chart_days.append(local_day)
            local_day += timedelta(days=1)

        donation_totals = (
            self.session.query(
                func.coalesce(
                    func.sum(
                        case(
                            (donation_window, Donations.volume_ml),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                previous_donation_window,
                                Donations.volume_ml,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
                *daily_columns,
            )
            .join(Appointment, Appointment.appointment_id == Donations.appointment_id)
            .filter(
                Appointment.branch_id.in_(branch_ids),
                Donations.status.in_(COLLECTED_DONATION_STATUSES),
                _not_deleted(Donations),
            )
            .one()
        )
        donation_volume, previous_donation_volume, *daily_volumes = donation_totals

        recent_donations = (
            self.session.query(Donations)
            .join(Appointment, Appointment.appointment_id == Donations.appointment_id)
            .options(
                joinedload(Donations.appointment)
                .joinedload(Appointment.donor)
                .joinedload(Donors.client)
                .joinedload(Client.person)
            )
            .filter(
                Appointment.branch_id.in_(branch_ids),
                _not_deleted(Donations),
            )
            .order_by(Donations.collected_at.desc(), Donations.id.desc())
            .limit(limit)
            .all()
        )

        return {
            "period": period,
            "period_start": period_start,
            "period_end": period_end,
            "last_updated_at": now,
            "metrics": {
                "total_units": total_units,
                "total_units_change_percent": _percent_change(
                    period_unit_count, previous_unit_count
                ),
                "pending_requests": pending_requests,
                "urgent_requests": urgent_requests,
                "registered_donors": registered_donors,
                "registered_donors_change_percent": _percent_change(
                    period_donors, previous_donors
                ),
                "expiring_units": expiring_count,
            },
            "inventory": {
                "total_units": total_units,
                "available_units": available_units,
                "reserved_units": reserved_units,
                "available_percent": (
                    round(available_units * 100 / total_units, 1)
                    if total_units
                    else 0.0
                ),
                "reserved_percent": (
                    round(reserved_units * 100 / total_units, 1)
                    if total_units
                    else 0.0
                ),
                "groups": [
                    {
                        "blood_group": blood_group,
                        "rh_factor": rh_factor,
                        "units": count,
                    }
                    for blood_group, rh_factor, count in groups
                ],
            },
            "donation_activity": {
                "units_collected": _unit_count(donation_volume),
                "change_percent": _percent_change(
                    _unit_count(donation_volume),
                    _unit_count(previous_donation_volume),
                ),
                "daily": [
                    {
                        "date": chart_day.isoformat(),
                        "day_label": (
                            "Mon",
                            "Tue",
                            "Wed",
                            "Thu",
                            "Fri",
                            "Sat",
                            "Sun",
                        )[chart_day.weekday()],
                        "units": _unit_count(volume),
                    }
                    for chart_day, volume in zip(chart_days, daily_volumes)
                ],
            },
            "request_queue": [
                self._request_payload(request, now)
                for request in requests
            ],
            "expiring_units": [
                self._expiring_unit_payload(unit, zone, today)
                for unit in expiring_records
            ],
            "recent_donations": [
                self._donation_payload(donation)
                for donation in recent_donations
            ],
        }

    def _count_donors(
        self,
        branch_ids: list[int],
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> int:
        query = (
            self.session.query(func.count(func.distinct(Donors.id)))
            .join(Client, Client.id == Donors.client_id)
            .join(Person, Person.id == Client.person_id)
            .join(BusinessClient, BusinessClient.client_id == Client.id)
            .filter(
                BusinessClient.business_branch_id.in_(branch_ids),
                _not_deleted(BusinessClient),
                _not_deleted(Client),
                _not_deleted(Person),
                _not_deleted(Donors),
            )
        )
        if start is not None and end is not None:
            query = query.filter(Person.enrollment_date >= start, Person.enrollment_date < end)
        return query.scalar() or 0

    @staticmethod
    def _request_payload(request: BloodRequest, now: datetime) -> dict:
        client = request.client
        person = client.person if client and not client.is_deleted else None
        if person is not None and (
            person.is_deleted or person.deleted_at is not None
        ):
            person = None
        if client is not None and client.is_deleted:
            person = None
        items = request.items
        facility = _display_name(person)
        if person is not None:
            facility = next(
                (
                    association.organization.name
                    for association in person.organization_people
                    if association.deleted_at is None
                    and association.organization is not None
                    and association.organization.deleted_at is None
                ),
                facility,
            )
        return {
            "request": {
                "id": request.id,
                "blood_group": request.blood_group,
                "rh_factor": request.rh_factor,
                "urgency_level": request.urgency_level,
                "status": request.status,
                "requested_at": _aware_utc(request.requested_at),
                "needed_by": _aware_utc(request.needed_by),
                "clinical_indication": request.clinical_indication,
            },
            "facility": facility,
            "component": next(
                (
                    item.component_type.name
                    for item in items
                    if item.component_type is not None
                ),
                None,
            ),
            "units": sum(item.quantity for item in items),
            "received_at": _aware_utc(request.requested_at),
            "received_label": _received_label(request.requested_at, now),
        }

    @staticmethod
    def _expiring_unit_payload(unit: BloodUnit, zone: ZoneInfo, today: date) -> dict:
        expires_at = _aware_utc(unit.expires_at)
        return {
            "unit": {
                "id": unit.id,
                "blood_group": unit.blood_group,
                "rh_factor": unit.rh_factor,
                "volume_ml": unit.volume_ml,
                "status": unit.status,
                "collected_at": _aware_utc(unit.collected_at),
                "expires_at": expires_at,
                "donation_id": unit.donation_id,
                "component_type_id": unit.component_type_id,
                "bank_id": unit.bank_id,
            },
            "component": unit.component.name if unit.component else None,
            "days_until_expiry": (expires_at.astimezone(zone).date() - today).days,
        }

    @staticmethod
    def _donation_payload(donation: Donations) -> dict:
        appointment = donation.appointment
        donor = appointment.donor if appointment else None
        client = donor.client if donor else None
        person = client.person if client and not client.is_deleted else None
        if donor is not None and donor.is_deleted:
            person = None
        display_name = _display_name(person)
        donation_data = {
            "id": donation.id,
            "appointment_id": donation.appointment_id,
            "donor_id": (
                donor.id
                if donor is not None
                and not donor.is_deleted
                and client is not None
                and not client.is_deleted
                and display_name is not None
                else None
            ),
            "donation_type": donation.donation_type,
            "status": donation.status,
            "collected_at": _aware_utc(donation.collected_at),
            "volume_ml": donation.volume_ml,
            "drive_id": donation.drive_id,
            "bag_lot_number": donation.bag_lot_number,
            "adverse_reaction": donation.adverse_reaction,
            "reaction_notes": donation.reaction_notes,
            "is_deleted": bool(donation.is_deleted),
        }
        donor_data = (
            {"id": donor.id, "display_name": display_name}
            if donor is not None
            and not donor.is_deleted
            and client is not None
            and not client.is_deleted
            and display_name
            else None
        )
        blood_group_label = None
        if donor_data is not None:
            blood_group_label = (
                f"{donor.blood_group.value}{'+' if donor.rh_factor == RhFactor.POS else '-'}"
            )
        return {
            "donation": donation_data,
            "donor": donor_data,
            "blood_group_label": blood_group_label,
        }
