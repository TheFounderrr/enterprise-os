import os
import smtplib
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["APP_ORIGIN"] = "http://localhost:3000"
os.environ["ALLOWED_ORIGINS"] = "http://localhost:3000"
os.environ["TRUSTED_HOSTS"] = ""
os.environ["TRUSTED_PROXIES"] = ""
os.environ["COOKIE_SECURE"] = "false"


class BrowserClient(TestClient):
    """Send the same CSRF bootstrap and request headers as the browser."""

    def request(self, method, url, **kwargs):
        headers = dict(kwargs.pop("headers", None) or {})
        if method.upper() not in {"GET", "HEAD", "OPTIONS"}:
            bootstrap = self.get("/api/auth/csrf", headers={"X-CSRF-Bootstrap": "1"})
            assert bootstrap.status_code == 200
            headers = {"Origin": "http://localhost:3000", "X-CSRF-Token": bootstrap.json()["token"], **headers}
        return super().request(method, url, headers=headers, **kwargs)


def synthetic_pdf():
    buffer = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.write(buffer)
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def disable_real_email(monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_SENDER", raising=False)

    def reject_smtp(*args, **kwargs):
        pytest.fail("Tests must intercept identity email before opening an SMTP connection.")

    monkeypatch.setattr(smtplib, "SMTP", reject_smtp)
