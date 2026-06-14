import asyncio
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from config import settings

logger = logging.getLogger(__name__)


async def send_stale_notification(
    to_email: str,
    org_name: str,
    app_name: str,
    stale_count: int,
    app_id: str,
) -> None:
    """Send a KB stale notification email.

    Uses SMTP credentials from settings. Silently logs and returns if SMTP
    is not configured — the caller never fails because of email delivery.
    """
    if not settings.SMTP_HOST or not settings.SMTP_FROM:
        logger.info(
            "Email skipped (SMTP not configured): stale notification for app=%s", app_id
        )
        return

    subject = f"[Vaakya] KB update needed — {app_name}"
    body_html = f"""
<html><body style="font-family:sans-serif;max-width:560px;margin:0 auto;padding:24px">
  <h2 style="color:#0d9488">Your app knowledge base needs updating</h2>
  <p>Hi {org_name},</p>
  <p>
    The knowledge base for <strong>{app_name}</strong> has been marked stale
    — <strong>{stale_count} step{'' if stale_count == 1 else 's'}</strong> may no longer
    reflect the current version of your app.
  </p>
  <p>
    <a href="{settings.FRONTEND_URL}/apps/{app_id}"
       style="display:inline-block;background:#0d9488;color:#fff;padding:10px 20px;
              border-radius:6px;text-decoration:none;font-weight:600">
      Update KB →
    </a>
  </p>
  <p style="color:#94a3b8;font-size:12px;margin-top:32px">
    You are receiving this because your organisation is registered on Vaakya.
  </p>
</body></html>
"""
    body_text = (
        f"Hi {org_name},\n\n"
        f"The knowledge base for {app_name} has been marked stale "
        f"({stale_count} step(s) need updating).\n\n"
        f"Update it here: {settings.FRONTEND_URL}/apps/{app_id}\n"
    )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = settings.SMTP_FROM
    msg["To"] = to_email
    msg.attach(MIMEText(body_text, "plain"))
    msg.attach(MIMEText(body_html, "html"))

    def _send() -> None:
        use_ssl = settings.SMTP_PORT == 465
        smtp_cls = smtplib.SMTP_SSL if use_ssl else smtplib.SMTP
        with smtp_cls(settings.SMTP_HOST, settings.SMTP_PORT) as smtp:
            if not use_ssl and settings.SMTP_PORT == 587:
                smtp.starttls()
            if settings.SMTP_USER and settings.SMTP_PASSWORD:
                smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            smtp.sendmail(settings.SMTP_FROM, [to_email], msg.as_string())
        logger.info(
            "Stale notification sent: to=%s  app=%s  stale=%d", to_email, app_id, stale_count
        )

    try:
        await asyncio.to_thread(_send)
    except Exception as exc:
        logger.warning("Failed to send stale notification email: %s", exc)
