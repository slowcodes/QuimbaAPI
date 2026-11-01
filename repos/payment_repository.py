from datetime import date, datetime
from typing import List, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from dtos.transaction import PaymentDTO, TransactionDTO
from models.auth import User
from models.client import Client, Person
from models.transaction import Transaction, PaymentMethod, TransactionType
from models.services.services import ServiceBooking
from models.transaction import Payments, ServiceType
from repos.auth_repository import UserRepository
from repos.client.client_repository import ClientRepository


class PaymentRepository:

    def __init__(self, db_session: Session):
        self.db_session = db_session
        # usr = get_current_user()

        self.user_id = 1  # usr.id

    def computeTransactionTotal(self, transaction_id: int):
        from repos.transaction_repository import TransactionRepository

        def _as_list(value):
            return value if isinstance(value, list) else []

        def _get_price(value):
            return value if isinstance(value, (int, float)) else 0

        def _get_bundle_price(package):
            collections = package.get("lab_service_bundle") or package.get("lab_collections") or []
            original_total = 0
            for collection in _as_list(collections):
                lab_service = collection.get("lab_service") or {}
                business_service = lab_service.get("business_service") or {}
                price_code = business_service.get("pc") or {}
                original_total += _get_price(price_code.get("service_price"))

            discount = _get_price(package.get("discount"))
            if discount <= 0:
                return original_total, original_total
            if discount <= 1:
                discounted_total = original_total * (1 - discount)
            elif discount <= 100:
                discounted_total = original_total * (1 - (discount / 100))
            else:
                discounted_total = max(0, original_total - discount)
            return original_total, discounted_total

        def _get_field(obj, name, default=None):
            if isinstance(obj, dict):
                return obj.get(name, default)
            return getattr(obj, name, default)

        def _compute_lab_service_total_price(labs):
            total = 0
            for lab in _as_list(labs):
                booking = _get_field(lab, "booking") or {}
                price_code = _get_field(booking, "price_code_rel") or {}
                total += _get_price(_get_field(price_code, "service_price"))
            return total

        transaction = TransactionRepository(self.db_session).get_by_id(transaction_id)
        if not transaction:
            return None

        services = transaction.get("sales_services") or {}

        consultations = _as_list(services.get("consultation_services"))
        labs = _as_list(services.get("lab_services"))
        dispensary = _as_list(services.get("dispensary_services"))
        enrollment = _as_list(services.get("enrollment"))

        consultation_total = sum(_get_price(s.get("price")) for s in consultations)
        enrollment_total = sum(_get_price(s.get("price")) for s in enrollment)
        lab_total = _compute_lab_service_total_price(labs)
        dispensary_total = sum(
            _get_price(d.get("selling_price")) * (d.get("quantity") or 1)
            for d in dispensary
        )

        lab_promo = 0
        for promo in _as_list(transaction.get("package_transactions")):
            original, discounted = _get_bundle_price(promo.get("package") or {})
            lab_promo += (original - discounted)

        subtotal = enrollment_total + consultation_total + lab_total + dispensary_total

        discount = transaction.get("discount")
        discount_value = _get_price(discount)
        total = subtotal - discount_value - lab_promo

        payments = _as_list(transaction.get("payment"))
        total_paid = sum(_get_price(p.get("amount")) for p in payments)

        balance = total - total_paid

        return {
            "consultationTotal": consultation_total,
            "labTotal": lab_total,
            "dispensaryTotal": dispensary_total,
            "subtotal": subtotal,
            "discount": discount,
            "total": total,
            "totalPaid": total_paid,
            "balance": balance,
        }

    def create_payment(self, payment: PaymentDTO) -> PaymentDTO:
        payment.user_id = self.user_id
        db_payment = Payments(**payment.dict())
        self.db_session.add(db_payment)
        self.db_session.commit()
        self.db_session.refresh(db_payment)

        # update transaction status to closed if full payment
        transaction = self.db_session.query(Transaction).filter(Transaction.id == db_payment.transaction_id).first()
        if transaction:
            total_paid = sum(p.amount for p in transaction.payment)
            if total_paid >= self.computeTransactionTotal(transaction.id)["total"]:
                transaction.status = 'Closed'
                self.db_session.commit()

        return PaymentDTO(
            id=db_payment.id,
            payment_date=db_payment.payment_date,
            payment_time=db_payment.payment_time,  # for response only
            amount=db_payment.amount,
            transaction_id=db_payment.transaction_id,
            payment_method=db_payment.payment_method
        )

    def get_payment(self, payment_id: int) -> TransactionDTO:
        return self.db_session.query(Payments).filter(Payments.id == payment_id).first()

    def get_transaction_payments(self, transaction_id: int) -> List[Payments]:
        return self.db_session.query(Payments).filter(Payments.transaction_id == transaction_id).all()

    def get_daily_payments(self, report_date: date) -> List[Payments]:
        return (
            self.db_session.query(Payments)
            .filter(
                Payments.payment_date == report_date,
                or_(Payments.is_deleted == False, Payments.is_deleted.is_(None)),  # noqa: E712
            )
            .options(
                joinedload(Payments.user).joinedload(User.person),
                joinedload(Payments.transaction)
                .joinedload(Transaction.user)
                .joinedload(User.person),
                joinedload(Payments.transaction)
                .joinedload(Transaction.sales_services)
                .joinedload(ServiceBooking.client)
                .joinedload(Client.person),
            )
            .order_by(Payments.payment_time.asc(), Payments.id.asc())
            .all()
        )

    def update_payment(self, payment_id: int, payment: PaymentDTO):
        db_payment = self.db_session.query(Payments).filter(Payments.id == payment_id).first()
        if db_payment:
            for key, value in payment.dict().items():
                setattr(db_payment, key, value)
            self.db_session.commit()
            self.db_session.refresh(db_payment)
        return db_payment

    def delete_payment(self, payment_id: int):
        db_payment = self.db_session.query(Payments).filter(Payments.id == payment_id).first()
        if db_payment:
            self.db_session.delete(db_payment)
            self.db_session.commit()
        return db_payment

    def get_payments_by_transaction_id(db: Session, transaction_id: int) -> List[Payments]:
        return db.query(Payments).filter(Payments.transaction_id == transaction_id).all()

    @staticmethod
    def _coerce_date(value) -> Optional[date]:
        if not value:
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            value = value.strip()
            if not value:
                return None
            try:
                return datetime.fromisoformat(value).date()
            except ValueError:
                return datetime.strptime(value[:10], "%Y-%m-%d").date()
        return value

    def _apply_date_filter(self, query, column, start_date=None, last_date=None):
        start_date = self._coerce_date(start_date)
        last_date = self._coerce_date(last_date)

        if start_date and last_date:
            return query.filter(column.between(start_date, last_date))
        if start_date:
            return query.filter(column >= start_date)
        if last_date:
            return query.filter(column <= last_date)
        return query

    def get_payments(self, limit=20, skip=0, transaction_type: str = None, client_id=0,
                     start_date: str = '', last_date: str = '', date_filter_status: str = '',
                     *, branch_id: int):

        # Base query
        rs = self.db_session.query(Payments)
        joined_transaction = False

        def join_transaction():
            nonlocal rs, joined_transaction
            if not joined_transaction:
                rs = rs.join(Transaction, Payments.transaction_id == Transaction.id)
                joined_transaction = True

        join_transaction()
        rs = rs.filter(Transaction.business_branch_id == branch_id)

        if transaction_type:
            try:
                method = PaymentMethod(transaction_type)
                rs = rs.filter(Payments.payment_method == method)
            except ValueError:
                try:
                    status = TransactionType(transaction_type)
                    if status != TransactionType.All:
                        join_transaction()
                        rs = rs.filter(Transaction.transaction_status == status)
                except ValueError:
                    pass

        if client_id != 0:
            join_transaction()
            rs = rs.join(ServiceBooking, ServiceBooking.transaction_id == Transaction.id) \
                .filter(ServiceBooking.client_id == client_id)

        if date_filter_status:
            try:
                status = TransactionType(date_filter_status)
                if status != TransactionType.All:
                    join_transaction()
                    rs = rs.filter(Transaction.transaction_status == status)
            except ValueError:
                pass

        rs = self._apply_date_filter(rs, Payments.payment_date, start_date, last_date)

        # get total amount before pagination
        total_amount_query = rs.with_entities(func.coalesce(func.sum(Payments.amount), 0)).scalar()

        response = rs.order_by(Payments.payment_date.desc(), Payments.id.desc()).offset(skip).limit(limit).all()

        # Format response
        payments = [PaymentDTO.from_orm(payment) for payment in response]

        return {
            'data': payments,
            'total': rs.count(),  # ✅ Uses correct grouped query
            'volume': total_amount_query  # ✅ Uses correct sum calculation
        }
