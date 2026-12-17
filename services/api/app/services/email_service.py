from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path

import aiosmtplib
import structlog
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.config import Settings, get_settings

log = structlog.get_logger()
_TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates" / "email"
_jinja = Environment(
    loader=FileSystemLoader(str(_TEMPLATES_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
)


@dataclass
class SentEmail:
    to: str
    subject: str
    text: str
    html: str


OUTBOX: list[SentEmail] = []


async def send_templated_email(
    *,
    to: str,
    subject: str,
    template_prefix: str,
    context: dict,
    settings: Settings | None = None,
) -> None:
    s = settings or get_settings()
    full_ctx = {**context, "subject": subject, "app_base_url": s.app_base_url.rstrip("/")}
    text_body = _jinja.get_template(f"{template_prefix}.txt").render(**full_ctx)
    html_body = _jinja.get_template(f"{template_prefix}.html").render(**full_ctx)

    if s.environment == "test":
        OUTBOX.append(SentEmail(to=to, subject=subject, text=text_body, html=html_body))
        return

    msg = EmailMessage()
    msg["From"] = s.mail_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    try:
        await aiosmtplib.send(msg, hostname=s.smtp_host, port=s.smtp_port)
    except Exception:
        log.warning("email.send_failed", to_domain=to.split("@")[-1])
