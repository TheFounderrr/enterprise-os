import logging
import json
import os
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from urllib.error import URLError

from .config import origin, security
from .security_config import load_smtp

logger = logging.getLogger(__name__)


def relay_configuration():
    if security.production:
        return security.smtp
    url = urlsplit(origin)
    local = (os.getenv("APP_ENV") in ("development", "test")
             and url.hostname in ("localhost", "127.0.0.1", "::1"))
    if url.scheme == "https" or local:
        return load_smtp(os.environ)
    return None


def configured():
    return bool(security.demo_mail_key) or relay_configuration() is not None


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def send_demo_link(recipient, subject, purpose, token, minutes):
    if recipient.lower() not in security.demo_recipients:
        return False
    payload = {"sender": {"email": security.demo_sender}, "to": [{"email": recipient}],
               "subject": subject, "textContent": f"Valid for {minutes} minutes: {origin}/#{purpose}={token}"}
    request = Request("https://api.brevo.com/v3/smtp/email", data=json.dumps(payload).encode(),
                      headers={"api-key": security.demo_mail_key, "Content-Type": "application/json"})
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=10) as response:
            return response.status == 201
    except (URLError, OSError):
        logger.warning("Demo identity email delivery failed")
        return False


def send_link(recipient, subject, purpose, token, minutes):
    if security.demo_mail_key:
        return send_demo_link(recipient, subject, purpose, token, minutes)
    relay = relay_configuration()
    if relay is None:
        return False
    try:
        message = EmailMessage()
        message["From"] = relay.sender
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(f"Ссылка действует {minutes} мин.: {origin}/#{purpose}={token}")
        with smtplib.SMTP(relay.host, relay.port, timeout=10) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if relay.username:
                smtp.login(relay.username, relay.password)
            smtp.send_message(message)
    except (OSError, ValueError, KeyError, smtplib.SMTPException) as error:
        logger.warning("Identity email delivery failed: %s", type(error).__name__)
        return False
    return True
