import asyncio
import importlib
from datetime import date, datetime, time

import pytest


def test_daily_report_service_sends_current_date_at_scheduled_time(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    report_service = importlib.import_module("services.daily_transaction_report_service")

    current_time = datetime(2026, 7, 23, 20, 29)
    sent_dates = []
    sleep_seconds = []

    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return current_time

    async def sleep_without_waiting(seconds):
        nonlocal current_time
        sleep_seconds.append(seconds)
        current_time = datetime(2026, 7, 23, 20, 30)

    def send_once(report_date):
        sent_dates.append(report_date)
        raise asyncio.CancelledError()

    monkeypatch.setattr(
        report_service,
        "_conf_setting_value",
        lambda parameter, default: "2030",
    )
    monkeypatch.setattr(report_service, "datetime", FixedDateTime)
    monkeypatch.setattr(report_service.asyncio, "sleep", sleep_without_waiting)
    monkeypatch.setattr(report_service, "send_daily_transaction_report_once", send_once)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(report_service.run_daily_transaction_report_service())

    assert sent_dates == [current_time.date()]
    assert sleep_seconds == [60]


def test_daily_report_time_parser_accepts_hhmm(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    report_service = importlib.import_module("services.daily_transaction_report_service")

    assert report_service._parse_schedule_time("2030") == time(20, 30)
    assert report_service._parse_schedule_time("20:30") == time(20, 30)


def test_daily_report_email_default_is_database_seed_value(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    report_service = importlib.import_module("services.daily_transaction_report_service")
    report_service = importlib.reload(report_service)

    assert report_service.DEFAULT_DAILY_TRANSACTION_REPORT_TO_EMAIL == "neomedgroup@gmail.com"


def test_daily_report_email_uses_conf_setting_recipient(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    report_service = importlib.import_module("services.daily_transaction_report_service")
    service = report_service.DailyTransactionReportService.__new__(report_service.DailyTransactionReportService)
    sent = {}

    class Setting:
        param_value = "admin@example.com"

    class FakeConfSettingRepository:
        def get_by_parameter(self, parameter):
            assert parameter == report_service.DAILY_TRANSACTION_REPORT_TO_EMAIL_PARAMETER
            return Setting()

    def fake_send_mail(**kwargs):
        sent.update(kwargs)
        return True

    service.conf_setting_repository = FakeConfSettingRepository()
    monkeypatch.setattr(report_service, "send_mail", fake_send_mail)

    assert service._send_email(
        {
            "report_date": date(2026, 7, 24),
            "summary": {
                "total_revenue": 0,
                "cash": 0,
                "pos": 0,
                "bank_transfer": 0,
                "balance": 0,
            },
        },
        b"pdf",
        "report.pdf",
        b"payment-pdf",
        "payments.pdf",
    )
    assert sent["to_email"] == "admin@example.com"
    assert [attachment["filename"] for attachment in sent["attachments"]] == ["report.pdf", "payments.pdf"]


def test_daily_report_scheduler_uses_conf_setting_time(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    report_service = importlib.import_module("services.daily_transaction_report_service")
    current_time = datetime(2026, 7, 23, 21, 54)
    sleep_seconds = []

    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return current_time

    async def sleep_without_waiting(seconds):
        sleep_seconds.append(seconds)
        raise asyncio.CancelledError()

    def setting_value(parameter, default):
        assert parameter == report_service.DAILY_TRANSACTION_REPORT_TIME_PARAMETER
        assert default == report_service.DEFAULT_DAILY_TRANSACTION_REPORT_TIME
        return "21:55"

    monkeypatch.setattr(report_service, "_conf_setting_value", setting_value)
    monkeypatch.setattr(report_service, "datetime", FixedDateTime)
    monkeypatch.setattr(report_service.asyncio, "sleep", sleep_without_waiting)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(report_service.run_daily_transaction_report_service())

    assert sleep_seconds == [60]


def test_daily_report_pdf_uses_formatted_layout(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    report_service = importlib.import_module("services.daily_transaction_report_service")
    service = report_service.DailyTransactionReportService.__new__(report_service.DailyTransactionReportService)

    pdf_content = service._render_pdf(
        {
            "report_date": date(2026, 7, 24),
            "summary": {
                "total_revenue": 25000,
                "cash": 10000,
                "pos": 5000,
                "bank_transfer": 10000,
                "balance": 0,
            },
            "details": [
                {
                    "transaction_id": 123,
                    "transaction_date": "2026-07-24",
                    "transaction_time": "14:35",
                    "client": "Ada Lovelace",
                    "agent": "Grace Hopper",
                    "services": "Consultation; Lab service; Pharmacy",
                    "status": "Completed",
                    "payments": "Cash: 10,000.00; PoS: 5,000.00",
                    "total": 25000,
                    "paid": 25000,
                    "balance": 0,
                }
            ],
        }
    )

    assert pdf_content.startswith(b"%PDF-1.4")
    assert b"/Helvetica-Bold" in pdf_content
    assert b"Daily Transaction Report" in pdf_content
    assert b"Summary" in pdf_content
    assert b"Transactions" in pdf_content
    assert b"Ada Lovelace" in pdf_content
    assert b"14:35" in pdf_content
    assert b"32.00 390.00 778.00 23.00 re" in pdf_content


def test_daily_payment_pdf_uses_summary_and_payment_details(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    report_service = importlib.import_module("services.daily_transaction_report_service")
    service = report_service.DailyTransactionReportService.__new__(report_service.DailyTransactionReportService)

    report = service._build_payment_report(
        [
            {
                "id": 1,
                "transaction_id": 1001,
                "payment_time": datetime(2026, 7, 24, 9, 15),
                "amount": 15000,
                "payment_method": report_service.PaymentMethod.Cash,
                "user": {
                    "username": "cashier",
                    "person": {"first_name": "Grace", "middle_name": None, "last_name": "Hopper"},
                },
                "transaction": {
                    "sales_services": {
                        "client": {"person": {"first_name": "Ada", "middle_name": None, "last_name": "Lovelace"}}
                    }
                },
            },
            {
                "id": 2,
                "transaction_id": 1002,
                "payment_time": datetime(2026, 7, 24, 10, 30),
                "amount": 5000,
                "payment_method": report_service.PaymentMethod.PoS,
                "user": {"username": "cashier"},
                "transaction": {"sales_services": {"client": {}}},
            },
        ],
        date(2026, 7, 24),
    )
    pdf_content = service._render_payment_pdf(report)

    assert report["summary"]["total_amount"] == 20000
    assert report["summary"]["cash"] == 15000
    assert report["summary"]["pos"] == 5000
    assert pdf_content.startswith(b"%PDF-1.4")
    assert b"Daily Payment Summary" in pdf_content
    assert b"Payments" in pdf_content
    assert b"Ada Lovelace" in pdf_content
    assert b"Grace Hopper" in pdf_content
    assert b"1001" in pdf_content
    assert b"15,000.00" in pdf_content


def test_daily_payment_report_uses_transaction_user_when_payment_user_is_missing(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    report_service = importlib.import_module("services.daily_transaction_report_service")
    service = report_service.DailyTransactionReportService.__new__(report_service.DailyTransactionReportService)

    report = service._build_payment_report(
        [
            {
                "id": 1,
                "transaction_id": 1001,
                "payment_time": datetime(2026, 7, 24, 9, 15),
                "amount": 15000,
                "payment_method": report_service.PaymentMethod.Cash,
                "user": None,
                "transaction": {
                    "user": {
                        "username": "nd_ekekwe",
                        "person": {"first_name": "Ndubuisi", "middle_name": None, "last_name": "Ekekwe"},
                    },
                    "sales_services": {"client": {}},
                },
            }
        ],
        date(2026, 7, 24),
    )

    assert report["details"][0]["received_by"] == "Ndubuisi Ekekwe"


def test_daily_report_rows_are_loaded_from_transaction_repository(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    report_service = importlib.import_module("services.daily_transaction_report_service")
    service = report_service.DailyTransactionReportService.__new__(report_service.DailyTransactionReportService)
    report_date = date(2026, 7, 25)
    calls = []

    class FakeTransactionRepository:
        def get_daily_transactions(self, value):
            calls.append(value)
            return {"data": [{"id": 123}], "total": 1}

    service.transaction_repository = FakeTransactionRepository()

    assert service._daily_transaction_rows(report_date) == [{"id": 123}]
    assert calls == [report_date]


def test_daily_report_builds_time_and_nested_service_names(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    report_service = importlib.import_module("services.daily_transaction_report_service")
    service = report_service.DailyTransactionReportService.__new__(report_service.DailyTransactionReportService)

    class FakePaymentRepository:
        def computeTransactionTotal(self, transaction_id):
            return {"total": 5000, "totalPaid": 5000, "balance": 0}

    service.payment_repository = FakePaymentRepository()

    report = service._build_report(
        [
            {
                "id": 456,
                "transaction_date": date(2026, 7, 26),
                "transaction_time": datetime(2026, 7, 26, 9, 45),
                "transaction_status": "Closed",
                "payment": [],
                "user_id": 1,
                "user": {"username": "agent"},
                "sales_services": {
                    "client": {"id": 10},
                    "consultation_services": [{"service_name": "Consultation - General"}],
                    "lab_services": [
                        {
                            "booking": {
                                "business_service": {
                                    "service": {"service_name": "Full Blood Count"}
                                }
                            }
                        }
                    ],
                    "dispensary_services": [{"sale": {"product": {"product_name": "Paracetamol"}}}],
                    "enrollment": [{"service_name": "New Client Enrollment"}],
                },
            }
        ],
        date(2026, 7, 26),
    )

    detail = report["details"][0]
    assert detail["transaction_time"] == "09:45"
    assert detail["services"] == (
        "Consultation - General; Full Blood Count; Paracetamol; New Client Enrollment"
    )
