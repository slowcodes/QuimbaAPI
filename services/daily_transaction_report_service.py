import asyncio
import base64
import html
import logging
import os
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from textwrap import wrap
from typing import Any, Iterable, Optional

from db import SessionLocal
from messaging.resend import send_mail
from models.logs import Channel
from models.transaction import PaymentMethod
from repos.conf_setting_repository import ConfSettingRepository
from repos.payment_repository import PaymentRepository
from repos.transaction_repository import TransactionRepository

logger = logging.getLogger(__name__)

DAILY_TRANSACTION_REPORT_TIME_PARAMETER = "Daily_transaction_report_time"
DAILY_TRANSACTION_REPORT_TO_EMAIL_PARAMETER = "Daily_transaction_recipient_email"
DEFAULT_DAILY_TRANSACTION_REPORT_TIME = "21:55"
DEFAULT_DAILY_TRANSACTION_REPORT_TO_EMAIL = "neomedgroup@gmail.com"
DAILY_TRANSACTION_REPORT_BCC_EMAIL = os.getenv("DAILY_TRANSACTION_REPORT_BCC_EMAIL", "charlesezenna@gmail.com")
REPORT_OUTPUT_DIR = Path(os.getenv("DAILY_TRANSACTION_REPORT_OUTPUT_DIR", "reports/daily_transactions"))


@dataclass
class DailyTransactionReportResult:
    report_date: date
    transaction_count: int
    pdf_path: Path
    email_sent: bool
    payment_count: int = 0
    payment_pdf_path: Optional[Path] = None


class SimplePDF:
    PAGE_WIDTH = 842
    PAGE_HEIGHT = 595
    MARGIN_X = 32
    MARGIN_BOTTOM = 34

    def __init__(self, title: str):
        self.title = title
        self.pages: list[list[str]] = []
        self.add_page()

    def add_page(self) -> None:
        self.pages.append([])

    def text(
        self,
        x: float,
        y: float,
        value: Any,
        size: int = 9,
        font: str = "regular",
        color: tuple[float, float, float] = (0.12, 0.16, 0.18),
    ) -> None:
        font_name = {"regular": "F1", "bold": "F2", "mono": "F3"}.get(font, "F1")
        self.pages[-1].append(
            f"BT {self._rgb(color)} rg /{font_name} {size} Tf {x:.2f} {y:.2f} Td "
            f"({self._escape_pdf_text(str(value))}) Tj ET"
        )

    def rect(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        fill: Optional[tuple[float, float, float]] = None,
        stroke: Optional[tuple[float, float, float]] = None,
    ) -> None:
        commands = ["q"]
        if fill:
            commands.append(f"{self._rgb(fill)} rg")
        if stroke:
            commands.append(f"{self._rgb(stroke)} RG")
        commands.append(f"{x:.2f} {y:.2f} {width:.2f} {height:.2f} re")
        if fill and stroke:
            commands.append("B")
        elif fill:
            commands.append("f")
        elif stroke:
            commands.append("S")
        commands.append("Q")
        self.pages[-1].append(" ".join(commands))

    def line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        color: tuple[float, float, float] = (0.78, 0.82, 0.84),
        width: float = 0.8,
    ) -> None:
        self.pages[-1].append(
            f"q {self._rgb(color)} RG {width:.2f} w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S Q"
        )

    def to_bytes(self) -> bytes:
        objects: list[bytes] = []
        page_ids: list[int] = []

        objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
        objects.append(b"")
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>")

        for page in self.pages:
            content_id = len(objects) + 2
            page_id = len(objects) + 1
            page_ids.append(page_id)
            objects.append(
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >> >> "
                f"/Contents {content_id} 0 R >>".encode("ascii")
            )
            objects.append(self._content_stream(page))

        kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
        objects[1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")

        pdf = bytearray(b"%PDF-1.4\n")
        offsets = [0]
        for idx, obj in enumerate(objects, start=1):
            offsets.append(len(pdf))
            pdf.extend(f"{idx} 0 obj\n".encode("ascii"))
            pdf.extend(obj)
            pdf.extend(b"\nendobj\n")

        xref_offset = len(pdf)
        pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
        pdf.extend(b"0000000000 65535 f \n")
        for offset in offsets[1:]:
            pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
        pdf.extend(
            f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
        )
        return bytes(pdf)

    def _content_stream(self, page: list[str]) -> bytes:
        content = "\n".join(page).encode("latin-1", errors="replace")
        return b"<< /Length " + str(len(content)).encode("ascii") + b" >>\nstream\n" + content + b"\nendstream"

    @staticmethod
    def _rgb(color: tuple[float, float, float]) -> str:
        return " ".join(f"{component:.3f}" for component in color)

    @staticmethod
    def _escape_pdf_text(text: str) -> str:
        return (
            str(text)
            .encode("latin-1", errors="replace")
            .decode("latin-1")
            .replace("\\", "\\\\")
            .replace("(", "\\(")
            .replace(")", "\\)")
        )


class DailyTransactionReportService:
    def __init__(self, db):
        self.db = db
        self.transaction_repository = TransactionRepository(db)
        self.payment_repository = PaymentRepository(db)
        self.conf_setting_repository = ConfSettingRepository(db)

    def generate_and_send(self, report_date: Optional[date] = None, send_email: bool = True) -> DailyTransactionReportResult:
        report_date = report_date or date.today()
        rows = self._daily_transaction_rows(report_date)
        payment_rows = self._daily_payment_rows(report_date)
        report = self._build_report(rows, report_date)
        payment_report = self._build_payment_report(payment_rows, report_date)
        pdf_content = self._render_pdf(report)
        payment_pdf_content = self._render_payment_pdf(payment_report)
        pdf_path = self._write_pdf(report_date, pdf_content)
        payment_pdf_path = self._write_payment_pdf(report_date, payment_pdf_content)
        email_sent = False

        if send_email:
            email_sent = self._send_email(
                report,
                pdf_content,
                pdf_path.name,
                payment_pdf_content,
                payment_pdf_path.name,
            )

        return DailyTransactionReportResult(
            report_date=report_date,
            transaction_count=len(rows),
            pdf_path=pdf_path,
            email_sent=email_sent,
            payment_count=len(payment_rows),
            payment_pdf_path=payment_pdf_path,
        )

    def _daily_transaction_rows(self, report_date: date) -> list[dict[str, Any]]:
        result = self.transaction_repository.get_daily_transactions(report_date)
        return result.get("data") or []

    def _daily_payment_rows(self, report_date: date) -> list[Any]:
        return self.payment_repository.get_daily_payments(report_date)

    def _build_report(self, rows: list[dict[str, Any]], report_date: date) -> dict[str, Any]:
        details = []
        summary = {
            "total_revenue": 0.0,
            "cash": 0.0,
            "pos": 0.0,
            "bank_transfer": 0.0,
            "balance": 0.0,
        }

        for transaction in rows:
            transaction_id = transaction.get("id")
            totals = self.payment_repository.computeTransactionTotal(transaction_id) or {}
            payments = transaction.get("payment") or []
            total = float(totals.get("total") or 0)
            paid = float(totals.get("totalPaid") or 0)
            balance = float(totals.get("balance") or 0)

            summary["total_revenue"] += total
            summary["balance"] += balance
            for payment in payments:
                amount = float(payment.get("amount") or 0)
                method = self._enum_value(payment.get("payment_method"))
                if method == PaymentMethod.Cash.value:
                    summary["cash"] += amount
                elif method == PaymentMethod.PoS.value:
                    summary["pos"] += amount
                elif method == PaymentMethod.BankTransfer.value:
                    summary["bank_transfer"] += amount

            details.append(
                {
                    "transaction_id": transaction_id,
                    "transaction_date": self._format_date(transaction.get("transaction_date")),
                    "transaction_time": self._format_time(transaction.get("transaction_time")),
                    "client": self._client_name(transaction),
                    "agent": self._agent_name(transaction),
                    "services": self._service_names(transaction),
                    "status": self._enum_value(transaction.get("transaction_status")),
                    "payments": self._payment_summary(payments),
                    "total": total,
                    "paid": paid,
                    "balance": balance,
                }
            )

        return {
            "report_date": report_date,
            "summary": summary,
            "details": details,
        }

    def _build_payment_report(self, payments: list[Any], report_date: date) -> dict[str, Any]:
        summary = {
            "total_amount": 0.0,
            "cash": 0.0,
            "pos": 0.0,
            "bank_transfer": 0.0,
            "paystack": 0.0,
        }
        details = []

        for payment in payments:
            amount = float(self._object_value(payment, "amount") or 0)
            method = self._enum_value(self._object_value(payment, "payment_method"))
            summary["total_amount"] += amount
            if method == PaymentMethod.Cash.value:
                summary["cash"] += amount
            elif method == PaymentMethod.PoS.value:
                summary["pos"] += amount
            elif method == PaymentMethod.BankTransfer.value:
                summary["bank_transfer"] += amount
            elif method == PaymentMethod.Paystack.value:
                summary["paystack"] += amount

            details.append(
                {
                    "payment_id": self._object_value(payment, "id"),
                    "transaction_id": self._object_value(payment, "transaction_id"),
                    "payment_time": self._format_time(self._object_value(payment, "payment_time")),
                    "client": self._payment_client_name(payment),
                    "received_by": self._payment_user_name(payment),
                    "payment_method": method,
                    "amount": amount,
                }
            )

        return {
            "report_date": report_date,
            "summary": summary,
            "details": details,
        }

    def _render_pdf(self, report: dict[str, Any]) -> bytes:
        title = "Daily Transaction Report"
        pdf = SimplePDF(title)
        summary = report["summary"]
        report_date = report["report_date"]
        generated_at = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
        details = report["details"]
        columns = [
            ("ID", 58),
            ("Time", 48),
            ("Client", 118),
            ("Agent", 96),
            ("Status", 70),
            ("Payments", 154),
            ("Total", 78),
            ("Paid", 78),
            ("Balance", 76),
        ]
        table_x = SimplePDF.MARGIN_X
        table_width = SimplePDF.PAGE_WIDTH - (SimplePDF.MARGIN_X * 2)
        row_height = 25

        def draw_header() -> None:
            pdf.rect(0, 548, SimplePDF.PAGE_WIDTH, 47, fill=(0.06, 0.27, 0.22))
            pdf.text(32, 574, "Quimba", size=10, font="bold", color=(0.86, 0.94, 0.90))
            pdf.text(32, 555, title, size=19, font="bold", color=(1, 1, 1))
            pdf.text(650, 573, "Report date", size=8, color=(0.78, 0.88, 0.84))
            pdf.text(650, 557, report_date.isoformat(), size=13, font="bold", color=(1, 1, 1))
            pdf.text(746, 573, "Generated", size=8, color=(0.78, 0.88, 0.84))
            pdf.text(746, 557, generated_at, size=9, color=(1, 1, 1))

        def draw_footer() -> None:
            pdf.line(32, 26, 810, 26, color=(0.84, 0.87, 0.88))
            pdf.text(32, 14, "Daily transaction report", size=7, color=(0.45, 0.50, 0.53))
            pdf.text(760, 14, f"Page {len(pdf.pages)}", size=7, color=(0.45, 0.50, 0.53))

        def draw_table_header(y: float) -> None:
            pdf.rect(table_x, y - 20, table_width, 23, fill=(0.93, 0.96, 0.95), stroke=(0.78, 0.84, 0.82))
            x = table_x
            for label, width in columns:
                pdf.text(x + 5, y - 12, label, size=8, font="bold", color=(0.12, 0.22, 0.20))
                x += width

        def start_page(include_summary: bool = False) -> float:
            if len(pdf.pages[-1]) > 0:
                draw_footer()
                pdf.add_page()
            draw_header()
            if not include_summary:
                pdf.text(32, 520, "Transactions", size=12, font="bold")
                draw_table_header(498)
                return 468
            return 0

        draw_header()
        pdf.text(32, 520, "Summary", size=12, font="bold")
        cards = [
            ("Transactions", str(len(details))),
            ("Total revenue", self._money(summary["total_revenue"])),
            ("Cash", self._money(summary["cash"])),
            ("POS", self._money(summary["pos"])),
            ("Bank transfer", self._money(summary["bank_transfer"])),
            ("Balance", self._money(summary["balance"])),
        ]
        card_width = 120
        for index, (label, value) in enumerate(cards):
            x = 32 + index * 130
            pdf.rect(x, 460, card_width, 45, fill=(0.98, 0.99, 0.98), stroke=(0.82, 0.87, 0.85))
            pdf.text(x + 8, 489, label, size=7, font="bold", color=(0.42, 0.48, 0.46))
            pdf.text(x + 8, 471, value, size=12, font="bold", color=(0.08, 0.23, 0.20))

        pdf.text(32, 432, "Transactions", size=12, font="bold")
        draw_table_header(410)
        y = 380

        for detail in report["details"]:
            service_lines = wrap(str(detail["services"]), width=136) or ["N/A"]
            height = row_height + (len(service_lines) * 10)
            if y - height < SimplePDF.MARGIN_BOTTOM:
                y = start_page()

            pdf.rect(table_x, y - height + 5, table_width, height, fill=(1, 1, 1), stroke=(0.87, 0.90, 0.91))
            row_values = [
                detail["transaction_id"],
                detail["transaction_time"],
                detail["client"],
                detail["agent"],
                detail["status"],
                detail["payments"],
                self._money(detail["total"]),
                self._money(detail["paid"]),
                self._money(detail["balance"]),
            ]
            x = table_x
            for (_, width), value in zip(columns, row_values):
                font = "mono" if width <= 78 else "regular"
                pdf.text(x + 5, y - 9, self._fit_text(value, width - 10), size=8, font=font)
                x += width

            service_y = y - 25
            pdf.text(table_x + 5, service_y, "Services:", size=7, font="bold", color=(0.39, 0.45, 0.47))
            for line in service_lines:
                pdf.text(table_x + 50, service_y, line, size=7, color=(0.39, 0.45, 0.47))
                service_y -= 10
            y -= height + 6

        if not report["details"]:
            pdf.rect(32, 340, table_width, 42, fill=(0.98, 0.99, 0.98), stroke=(0.86, 0.89, 0.90))
            pdf.text(48, 364, "No transactions found for this date.", size=10, color=(0.34, 0.40, 0.42))

        draw_footer()
        return pdf.to_bytes()

    def _write_pdf(self, report_date: date, pdf_content: bytes) -> Path:
        REPORT_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        pdf_path = REPORT_OUTPUT_DIR / f"daily_transaction_report_{report_date.isoformat()}.pdf"
        pdf_path.write_bytes(pdf_content)
        return pdf_path

    def _render_payment_pdf(self, report: dict[str, Any]) -> bytes:
        title = "Daily Payment Summary"
        pdf = SimplePDF(title)
        summary = report["summary"]
        report_date = report["report_date"]
        generated_at = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
        details = report["details"]
        columns = [
            ("Payment ID", 72),
            ("Time", 48),
            ("Txn ID", 70),
            ("Client", 170),
            ("Received by", 140),
            ("Method", 98),
            ("Amount", 100),
        ]
        table_x = SimplePDF.MARGIN_X
        table_width = SimplePDF.PAGE_WIDTH - (SimplePDF.MARGIN_X * 2)

        def draw_header() -> None:
            pdf.rect(0, 548, SimplePDF.PAGE_WIDTH, 47, fill=(0.06, 0.27, 0.22))
            pdf.text(32, 574, "Quimba", size=10, font="bold", color=(0.86, 0.94, 0.90))
            pdf.text(32, 555, title, size=19, font="bold", color=(1, 1, 1))
            pdf.text(650, 573, "Report date", size=8, color=(0.78, 0.88, 0.84))
            pdf.text(650, 557, report_date.isoformat(), size=13, font="bold", color=(1, 1, 1))
            pdf.text(746, 573, "Generated", size=8, color=(0.78, 0.88, 0.84))
            pdf.text(746, 557, generated_at, size=9, color=(1, 1, 1))

        def draw_footer() -> None:
            pdf.line(32, 26, 810, 26, color=(0.84, 0.87, 0.88))
            pdf.text(32, 14, "Daily payment summary", size=7, color=(0.45, 0.50, 0.53))
            pdf.text(760, 14, f"Page {len(pdf.pages)}", size=7, color=(0.45, 0.50, 0.53))

        def draw_table_header(y: float) -> None:
            pdf.rect(table_x, y - 20, table_width, 23, fill=(0.93, 0.96, 0.95), stroke=(0.78, 0.84, 0.82))
            x = table_x
            for label, width in columns:
                pdf.text(x + 5, y - 12, label, size=8, font="bold", color=(0.12, 0.22, 0.20))
                x += width

        def start_page() -> float:
            draw_footer()
            pdf.add_page()
            draw_header()
            pdf.text(32, 520, "Payments", size=12, font="bold")
            draw_table_header(498)
            return 468

        draw_header()
        pdf.text(32, 520, "Summary", size=12, font="bold")
        cards = [
            ("Payments", str(len(details))),
            ("Total amount", self._money(summary["total_amount"])),
            ("Cash", self._money(summary["cash"])),
            ("POS", self._money(summary["pos"])),
            ("Bank transfer", self._money(summary["bank_transfer"])),
            ("Paystack", self._money(summary["paystack"])),
        ]
        card_width = 120
        for index, (label, value) in enumerate(cards):
            x = 32 + index * 130
            pdf.rect(x, 460, card_width, 45, fill=(0.98, 0.99, 0.98), stroke=(0.82, 0.87, 0.85))
            pdf.text(x + 8, 489, label, size=7, font="bold", color=(0.42, 0.48, 0.46))
            pdf.text(x + 8, 471, value, size=12, font="bold", color=(0.08, 0.23, 0.20))

        pdf.text(32, 432, "Payments", size=12, font="bold")
        draw_table_header(410)
        y = 380

        for detail in details:
            if y - 28 < SimplePDF.MARGIN_BOTTOM:
                y = start_page()

            pdf.rect(table_x, y - 20, table_width, 24, fill=(1, 1, 1), stroke=(0.87, 0.90, 0.91))
            row_values = [
                detail["payment_id"],
                detail["payment_time"],
                detail["transaction_id"],
                detail["client"],
                detail["received_by"],
                detail["payment_method"],
                self._money(detail["amount"]),
            ]
            x = table_x
            for (_, width), value in zip(columns, row_values):
                font = "mono" if width <= 100 else "regular"
                pdf.text(x + 5, y - 9, self._fit_text(value, width - 10), size=8, font=font)
                x += width
            y -= 28

        if not details:
            pdf.rect(32, 340, table_width, 42, fill=(0.98, 0.99, 0.98), stroke=(0.86, 0.89, 0.90))
            pdf.text(48, 364, "No payments found for this date.", size=10, color=(0.34, 0.40, 0.42))

        draw_footer()
        return pdf.to_bytes()

    def _write_payment_pdf(self, report_date: date, pdf_content: bytes) -> Path:
        REPORT_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        pdf_path = REPORT_OUTPUT_DIR / f"daily_payment_summary_{report_date.isoformat()}.pdf"
        pdf_path.write_bytes(pdf_content)
        return pdf_path

    def _send_email(
        self,
        report: dict[str, Any],
        pdf_content: bytes,
        filename: str,
        payment_pdf_content: bytes,
        payment_filename: str,
    ) -> bool:
        subject = f"Daily transaction report - {report['report_date'].isoformat()}"
        summary = report["summary"]
        to_email = self._conf_setting_value(
            DAILY_TRANSACTION_REPORT_TO_EMAIL_PARAMETER,
            DEFAULT_DAILY_TRANSACTION_REPORT_TO_EMAIL,
        )
        return bool(
            send_mail(
                to_email=to_email,
                subject=subject,
                html=(
                    f"<p>Please find attached the daily transaction report for "
                    f"{html.escape(report['report_date'].isoformat())}.</p>"
                    "<ul>"
                    f"<li>Total revenue: {html.escape(self._money(summary['total_revenue']))}</li>"
                    f"<li>Cash: {html.escape(self._money(summary['cash']))}</li>"
                    f"<li>POS: {html.escape(self._money(summary['pos']))}</li>"
                    f"<li>Bank transfer: {html.escape(self._money(summary['bank_transfer']))}</li>"
                    f"<li>Balance: {html.escape(self._money(summary['balance']))}</li>"
                    "</ul>"
                ),
                attachments=[
                    {
                        "filename": filename,
                        "content": base64.b64encode(pdf_content).decode("ascii"),
                        "content_type": "application/pdf",
                    },
                    {
                        "filename": payment_filename,
                        "content": base64.b64encode(payment_pdf_content).decode("ascii"),
                        "content_type": "application/pdf",
                    }
                ],
                bcc=[DAILY_TRANSACTION_REPORT_BCC_EMAIL],
                background=False,
                transaction_id=f"daily-report-{report['report_date'].isoformat()}",
                channel=Channel.Email,
            )
        )

    @classmethod
    def _service_names(cls, transaction: dict[str, Any]) -> str:
        services = transaction.get("sales_services") or {}
        names = []
        for key in ("consultation_services", "lab_services", "dispensary_services", "enrollment"):
            value = services.get(key) or []
            if not isinstance(value, list):
                continue
            for item in value:
                if not isinstance(item, dict):
                    continue
                name = cls._service_name(item)
                if name:
                    names.append(str(name))
        return "; ".join(names) if names else "N/A"

    @classmethod
    def _service_name(cls, item: dict[str, Any]) -> Optional[str]:
        for key in ("service_name", "product", "booked_service", "lab_service_name", "product_name"):
            value = item.get(key)
            if value:
                return str(value)

        nested_paths = (
            ("lab_service", "lab_service_name"),
            ("booking", "business_service", "service_name"),
            ("booking", "business_service", "service", "service_name"),
            ("business_service", "service_name"),
            ("business_service", "service", "service_name"),
            ("sale", "product", "product_name"),
            ("product", "product_name"),
            ("prescription", "product"),
        )
        for path in nested_paths:
            value = cls._nested_value(item, path)
            if value:
                return str(value)
        return None

    @staticmethod
    def _nested_value(value: dict[str, Any], path: tuple[str, ...]) -> Any:
        current: Any = value
        for key in path:
            if not isinstance(current, dict):
                return None
            current = current.get(key)
        return current

    @classmethod
    def _client_name(cls, transaction: dict[str, Any]) -> str:
        client = ((transaction.get("sales_services") or {}).get("client") or {})
        person = client.get("person") or {}
        if cls._join_name(person):
            return cls._join_name(person)
        if client.get("id"):
            return f"Client #{client.get('id')}"
        return "N/A"

    @classmethod
    def _agent_name(cls, transaction: dict[str, Any]) -> str:
        user = transaction.get("user") or {}
        person = user.get("person") or {}
        return cls._join_name(person) or user.get("username") or f"User #{transaction.get('user_id')}"

    @staticmethod
    def _join_name(person: dict[str, Any]) -> str:
        return " ".join(
            str(part)
            for part in [person.get("first_name"), person.get("middle_name"), person.get("last_name")]
            if part
        ).strip()

    @classmethod
    def _payment_summary(cls, payments: Iterable[dict[str, Any]]) -> str:
        parts = []
        for payment in payments:
            parts.append(f"{cls._enum_value(payment.get('payment_method'))}: {cls._money(payment.get('amount') or 0)}")
        return "; ".join(parts) if parts else "N/A"

    @staticmethod
    def _format_date(value: Any) -> str:
        if hasattr(value, "date"):
            return value.date().isoformat()
        if isinstance(value, str) and len(value) >= 10:
            return value[:10]
        return str(value or "")

    @staticmethod
    def _format_time(value: Any) -> str:
        if hasattr(value, "strftime"):
            return value.strftime("%H:%M")
        if isinstance(value, str):
            try:
                return datetime.fromisoformat(value).strftime("%H:%M")
            except ValueError:
                return value[11:16] if len(value) >= 16 else value
        return str(value or "")

    @staticmethod
    def _enum_value(value: Any) -> str:
        return value.value if hasattr(value, "value") else str(value or "")

    @staticmethod
    def _money(value: Any) -> str:
        return f"{float(value or 0):,.2f}"

    @staticmethod
    def _fit_text(value: Any, width: int) -> str:
        text = str(value or "")
        max_chars = max(4, int(width / 4.4))
        if len(text) <= max_chars:
            return text
        return text[: max_chars - 3] + "..."

    @staticmethod
    def _fixed_row(values: list[Any], widths: list[int]) -> str:
        return " ".join(str(value)[:width].ljust(width) for value, width in zip(values, widths))

    @staticmethod
    def _object_value(value: Any, field: str, default: Any = None) -> Any:
        if isinstance(value, dict):
            return value.get(field, default)
        return getattr(value, field, default)

    @classmethod
    def _payment_client_name(cls, payment: Any) -> str:
        transaction = cls._object_value(payment, "transaction") or {}
        sales_services = cls._object_value(transaction, "sales_services") or {}
        client = cls._object_value(sales_services, "client") or {}
        person = cls._object_value(client, "person") or {}
        return cls._person_name(person) or "N/A"

    @classmethod
    def _payment_user_name(cls, payment: Any) -> str:
        user = cls._object_value(payment, "user") or {}
        if not user:
            transaction = cls._object_value(payment, "transaction") or {}
            user = cls._object_value(transaction, "user") or {}
        person = cls._object_value(user, "person") or {}
        user_id = cls._object_value(payment, "user_id") or cls._object_value(user, "id")
        return cls._person_name(person) or cls._object_value(user, "username") or (f"User #{user_id}" if user_id else "N/A")

    @classmethod
    def _person_name(cls, person: Any) -> str:
        return " ".join(
            str(part)
            for part in [
                cls._object_value(person, "first_name"),
                cls._object_value(person, "middle_name"),
                cls._object_value(person, "last_name"),
            ]
            if part
        ).strip()

    def _conf_setting_value(self, parameter: str, default: str) -> str:
        try:
            setting = self.conf_setting_repository.get_by_parameter(parameter)
        except Exception:
            logger.exception("Failed to load conf_setting parameter=%s", parameter)
            return default

        if setting and setting.param_value:
            return setting.param_value
        return default


def send_daily_transaction_report(report_date: Optional[date] = None, send_email: bool = True) -> DailyTransactionReportResult:
    db = SessionLocal()
    try:
        return DailyTransactionReportService(db).generate_and_send(report_date=report_date, send_email=send_email)
    except Exception:
        db.rollback()
        logger.exception("Failed to generate daily transaction report")
        raise
    finally:
        db.close()


def send_daily_transaction_report_once(report_date: date) -> Optional[DailyTransactionReportResult]:
    REPORT_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    lock_path = REPORT_OUTPUT_DIR / f"daily_transaction_report_{report_date.isoformat()}.sent"
    try:
        fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        logger.info("Daily transaction report already sent for %s", report_date)
        return None

    lock_file_open = True
    try:
        result = send_daily_transaction_report(report_date, send_email=True)
        with os.fdopen(fd, "w") as lock_file:
            lock_file_open = False
            lock_file.write(datetime.now().astimezone().isoformat())
        if not result.email_sent:
            lock_path.unlink(missing_ok=True)
        return result
    except Exception:
        if lock_file_open:
            os.close(fd)
        lock_path.unlink(missing_ok=True)
        raise


def _next_run_at(now: datetime, schedule_time: time) -> datetime:
    run_at = datetime.combine(now.date(), schedule_time, tzinfo=now.tzinfo)
    if run_at <= now:
        run_at += timedelta(days=1)
    return run_at


def _parse_schedule_time(value: str) -> time:
    normalized = value.strip()
    if ":" in normalized:
        hour, minute = normalized.split(":", maxsplit=1)
    elif len(normalized) == 4 and normalized.isdigit():
        hour, minute = normalized[:2], normalized[2:]
    else:
        raise ValueError("DAILY_TRANSACTION_REPORT_TIME must be in HH:MM or HHMM format")
    return time(hour=int(hour), minute=int(minute))


def _conf_setting_value(parameter: str, default: str) -> str:
    db = SessionLocal()
    try:
        setting = ConfSettingRepository(db).get_by_parameter(parameter)
        if setting and setting.param_value:
            return setting.param_value
        return default
    except Exception:
        logger.exception("Failed to load conf_setting parameter=%s", parameter)
        return default
    finally:
        db.close()


async def run_daily_transaction_report_service() -> None:
    while True:
        schedule_time = _parse_schedule_time(
            _conf_setting_value(DAILY_TRANSACTION_REPORT_TIME_PARAMETER, DEFAULT_DAILY_TRANSACTION_REPORT_TIME)
        )
        logger.info("Daily transaction report service scheduled for %s", schedule_time.strftime("%H:%M"))
        now = datetime.now().astimezone()
        run_at = _next_run_at(now, schedule_time)
        await asyncio.sleep((run_at - now).total_seconds())

        report_date = run_at.date()
        try:
            result = send_daily_transaction_report_once(report_date)
            if result is None:
                pass
            else:
                logger.info(
                    "Daily transaction report generated: date=%s transactions=%s pdf=%s email_sent=%s",
                    result.report_date,
                    result.transaction_count,
                    result.pdf_path,
                    result.email_sent,
                )
        except Exception:
            logger.exception("Daily transaction report service failed")
