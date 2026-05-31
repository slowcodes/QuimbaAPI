import logging
import os
from datetime import datetime, timezone
from threading import Thread
from typing import Optional

import resend
from dotenv import load_dotenv
from models.logs import Channel, LogType, Status

logger = logging.getLogger(__name__)

load_dotenv()


def _enum_value(value):
    return value.value if hasattr(value, "value") else value


def _log_email_event(
    log_method,
    log_type: LogType,
    status: Status,
    channel: Channel,
    transaction_id,
    message: str,
    *args,
    **kwargs,
):
    log_method(
        "log_time=%s log_type=%s status=%s channel=%s transaction_id=%s message=%s",
        datetime.now(timezone.utc).isoformat(),
        _enum_value(log_type),
        _enum_value(status),
        _enum_value(channel),
        transaction_id,
        message % args if args else message,
        **kwargs,
    )


def _send_mail(
    to_email: str,
    subject: str,
    html: str,
    from_email: str,
    attachments: Optional[list[dict]] = None,
    bcc: Optional[list[str] | str] = None,
    transaction_id: Optional[int | str] = None,
    channel: Channel = Channel.Email,
) -> bool:
    api_key = os.getenv("RESEND_API_KEY")
    if not api_key:
        _log_email_event(
            logger.error,
            LogType.ERROR,
            Status.Failure,
            channel,
            transaction_id,
            "Resend config missing; email not sent.",
        )
        return False

    resend.api_key = api_key
    try:
        params = {
            "from": from_email,
            "to": [to_email],
            "subject": subject,
            "html": html,
        }
        if attachments:
            params["attachments"] = attachments
        if bcc:
            params["bcc"] = bcc

        response = resend.Emails.send(params)
    except Exception:
        _log_email_event(
            logger.exception,
            LogType.ERROR,
            Status.Failure,
            channel,
            transaction_id,
            "Failed to send Resend email.",
        )
        return False

    _log_email_event(
        logger.info,
        LogType.INFO,
        Status.Success,
        channel,
        transaction_id,
        "Resend email sent: %s",
        response,
    )
    return True


def send_mail(
    to_email: Optional[str] = None,
    subject: str = "Hello World",
    html: str = "<p>Congrats on sending your <strong>first email</strong>!</p>",
    from_email: Optional[str] = None,
    attachments: Optional[list[dict]] = None,
    bcc: Optional[list[str] | str] = None,
    background: bool = True,
    transaction_id: Optional[int | str] = None,
    channel: Channel = Channel.Email,
):
    to_email = to_email or os.getenv("RESEND_TO_EMAIL")
    from_email = from_email or os.getenv("RESEND_FROM_EMAIL", "onboarding@resend.dev")

    if not to_email:
        _log_email_event(
            logger.error,
            LogType.ERROR,
            Status.Failure,
            channel,
            transaction_id,
            "RESEND_TO_EMAIL missing; email not sent.",
        )
        return False

    if not background:
        return _send_mail(to_email, subject, html, from_email, attachments, bcc, transaction_id, channel)

    thread = Thread(
        target=_send_mail,
        args=(to_email, subject, html, from_email, attachments, bcc, transaction_id, channel),
        daemon=False,
    )
    thread.start()
    return thread
