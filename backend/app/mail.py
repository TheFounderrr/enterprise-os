import logging
import os
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlsplit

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
    return relay_configuration() is not None


def send_link(recipient, subject, purpose, token, minutes):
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
