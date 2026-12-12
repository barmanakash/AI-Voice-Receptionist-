"""Email and WhatsApp senders. Each returns "sent" (accepted by the provider) or "logged".

"logged" is the development mode: nothing leaves the machine and it is never shown as sent.
"""
import json
import logging
import smtplib
import ssl
import urllib.request
from email.message import EmailMessage

from app.core.config import get_settings

logger = logging.getLogger("voice_receptionist.notifications")


def send_email(to: str, subject: str, body: str) -> str:
    s = get_settings()
    if s.email_provider == "console":
        logger.info("Email not sent (console mode): %s", subject)
        return "logged"
    if s.email_provider != "smtp":
        raise RuntimeError("Unsupported EMAIL_PROVIDER")
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = s.smtp_from, to, subject
    message.set_content(body)
    context = ssl.create_default_context()
    if s.smtp_port == 465:
        server = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=20, context=context)
    else:
        server = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20)
    with server:
        if s.smtp_port != 465:
            server.starttls(context=context)
        if s.smtp_user:
            server.login(s.smtp_user, s.smtp_password)
        server.send_message(message)
    return "sent"


def send_whatsapp(to: str, body: str) -> str:
    """Meta WhatsApp Cloud API, using one pre-approved template with a single {{1}} variable."""
    s = get_settings()
    if s.whatsapp_provider == "console":
        logger.info("WhatsApp not sent (console mode)")
        return "logged"
    if s.whatsapp_provider != "meta" or not s.whatsapp_api_version:
        raise RuntimeError("WhatsApp is not configured")
    payload = {
        "messaging_product": "whatsapp", "to": to.lstrip("+"), "type": "template",
        "template": {
            "name": s.whatsapp_template, "language": {"code": s.whatsapp_template_language},
            "components": [{"type": "body", "parameters": [
                {"type": "text", "text": " ".join(body.split())}]}]},
    }
    request = urllib.request.Request(
        f"https://graph.facebook.com/{s.whatsapp_api_version}/{s.whatsapp_phone_number_id}/messages",
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {s.whatsapp_token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=20):  # raises on HTTP errors
        return "sent"
