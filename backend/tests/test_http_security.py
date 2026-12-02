import asyncio
import secrets

import pytest
from httpx import ASGITransport, AsyncClient
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url
from starlette.responses import Response

from app import auth, http_security, mail, seed
from app.config import security
from app.main import app
from app.security_config import load_security
from app.settings import ConfigurationError

ORIGIN = "http://localhost:3000"
PUBLIC = "https://workspace.example.com"


@pytest.fixture
def production_env():
    return {
        "APP_ENV": "production", "APP_ORIGIN": PUBLIC, "ALLOWED_ORIGINS": PUBLIC,
        "TRUSTED_HOSTS": "workspace.example.com", "TRUSTED_PROXIES": "192.0.2.10",
        "COOKIE_SECURE": "true", "CSRF_SECRET": secrets.token_hex(32),
        "SMTP_HOST": "mail.example.com", "SMTP_SENDER": "office@example.com",
        "SMTP_USERNAME": "office", "SMTP_PASSWORD": secrets.token_urlsafe(32),
    }


@pytest.fixture
def production_db():
    return make_url("postgresql+psycopg://workspace@db.example.com/enterprise?sslmode=verify-full").set(
        password=secrets.token_urlsafe(32),
    )


@pytest.mark.parametrize(("name", "value"), [
    ("APP_ORIGIN", "http://workspace.example.com"), ("APP_ORIGIN", PUBLIC + "/"),
    ("ALLOWED_ORIGINS", "*"), ("ALLOWED_ORIGINS", ""), ("TRUSTED_HOSTS", "*"),
    ("TRUSTED_PROXIES", "*"), ("TRUSTED_PROXIES", "0.0.0.0/0"), ("TRUSTED_PROXIES", ""),
    ("COOKIE_SECURE", "false"), ("CSRF_SECRET", ""), ("CSRF_SECRET", "0" * 64),
    ("CSRF_SECRET", bytes(range(1, 240, 34)).hex() * 4),
    ("SMTP_HOST", ""), ("SMTP_PORT", "invalid"), ("SMTP_PASSWORD", ""),
    ("APP_DEBUG", "true"), ("DEMO_SEED", "true"),
])
def test_production_rejects_unsafe_settings(production_env, production_db, name, value):
    production_env[name] = value
    with pytest.raises(ConfigurationError) as error:
        load_security(production_db, production_env)
    if production_env["SMTP_PASSWORD"]:
        assert production_env["SMTP_PASSWORD"] not in str(error.value)


def test_production_rejects_unsafe_databases(production_env, production_db):
    for url in (make_url("sqlite://"), production_db.set(username="postgres"),
                production_db.set(password="password"), production_db.set(query={"sslmode": "require"})):
        with pytest.raises(ConfigurationError, match="PostgreSQL"):
            load_security(url, production_env)


def test_demo_requires_edge_authentication_and_keeps_csrf(production_env, production_db):
    edge = secrets.token_hex(32)
    env = {**production_env, "APP_ENV": "demo", "DEMO_EDGE_KEY": edge,
           "DEMO_MAIL_KEY": secrets.token_urlsafe(32), "DEMO_MAIL_SENDER": "office@example.com",
           "DEMO_MAIL_RECIPIENTS": "fixture@example.com"}
    with pytest.raises(ConfigurationError, match="channel_binding"):
        load_security(production_db, env)
    production_db = production_db.update_query_dict({"channel_binding": "require"})
    for override in ({"sslrootcert": "untrusted.pem"}, {"channel_binding": "prefer"}):
        with pytest.raises(ConfigurationError, match="channel_binding"):
            load_security(production_db.update_query_dict(override), env)
    with pytest.raises(ConfigurationError):
        load_security(production_db, {**env, "DEMO_EDGE_KEY": ""})
    settings = load_security(production_db, env)
    assert settings.production and settings.smtp is None
    assert not load_security(production_db, {**env, "APP_ENV": "production"}).demo_edge_key
    demo = FastAPI()
    demo.add_middleware(http_security.HttpSecurity, settings=settings)
    demo.include_router(auth.router, prefix="/api")
    with TestClient(demo, base_url=PUBLIC) as client:
        headers = {"x-forwarded-proto": "https", "x-enterprise-client-ip": "192.0.2.123",
                   "x-csrf-bootstrap": "1"}
        assert client.get("/api/auth/csrf", headers=headers).status_code == 400
        headers["x-enterprise-demo-edge"] = edge
        for name, value in (("x-enterprise-demo-edge", edge), ("x-forwarded-proto", "https"),
                            ("x-enterprise-client-ip", "192.0.2.124")):
            assert client.get("/api/auth/csrf", headers=[*headers.items(), (name, value)]).status_code == 400
        response = client.get("/api/auth/csrf", headers=headers)
        assert response.status_code == 200
        assert "__Host-enterprise_csrf=" in response.headers["set-cookie"]
        assert "HttpOnly" in response.headers["set-cookie"] and "Secure" in response.headers["set-cookie"]
        assert client.post("/api/auth/login", headers={**headers, "Origin": PUBLIC}).status_code == 403


def test_demo_bounds_in_flight_requests():
    from dataclasses import replace

    async def exercise():
        entered = asyncio.Queue()
        release = asyncio.Event()
        edge = secrets.token_hex(32)
        demo = FastAPI()
        demo.add_middleware(http_security.HttpSecurity,
                            settings=replace(security, environment="demo", demo_edge_key=edge))

        @demo.get("/api/auth/login")
        async def work():
            entered.put_nowait(True)
            await release.wait()
            return {"done": True}

        headers = {"x-enterprise-demo-edge": edge, "x-forwarded-proto": "https",
                   "x-enterprise-client-ip": "192.0.2.123"}
        async with AsyncClient(transport=ASGITransport(app=demo), base_url=PUBLIC, headers=headers) as client:
            path = "/api/auth/login"
            pending = [asyncio.create_task(client.get(path)) for _ in range(2)]
            try:
                for _ in pending:
                    await asyncio.wait_for(entered.get(), timeout=2)
                assert (await client.get(path)).status_code == 503
            finally:
                release.set()
                assert [response.status_code for response in await asyncio.gather(*pending)] == [200, 200]
            assert (await client.get(path)).status_code == 200

    asyncio.run(exercise())


def test_demo_mail_denies_unlisted_recipient_before_network(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(mail, "security", SimpleNamespace(
        demo_mail_key=secrets.token_urlsafe(32), demo_recipients=("fixture@example.com",),
    ))
    monkeypatch.setattr(mail, "build_opener", lambda *args: pytest.fail("Unexpected network call"))
    assert not mail.send_link("outside@example.com", "Invitation", "invite", "fixture", 5)


def test_production_seed_command_stops_before_database(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(SystemExit, match="Demo seed requires"):
        seed.main()


def bootstrap(client):
    response = client.get("/api/auth/csrf", headers={"X-CSRF-Bootstrap": "1"})
    assert response.status_code == 200
    return response.json()["token"]


def test_csrf_auth_origin_and_cookie_binding():
    with TestClient(app) as first, TestClient(app) as second:
        assert first.get("/api/auth/csrf").status_code == 403
        assert first.post("/api/auth/login", headers={"Origin": ORIGIN}).status_code == 403
        token = bootstrap(first)
        bootstrap(second)
        headers = {"X-CSRF-Token": token, "Origin": ORIGIN}
        for override in ({"Origin": "null"}, {"Origin": "https://foreign.example"},
                         {"X-CSRF-Token": "invalid"}):
            assert first.post("/api/auth/login", headers={**headers, **override}).status_code == 403
        assert second.post("/api/auth/login", headers=headers).status_code == 403
        assert first.post("/api/auth/login", headers={"X-CSRF-Token": token}).status_code == 403
        assert first.post("/api/auth/login", headers={"X-CSRF-Token": token,
                                                    "Referer": ORIGIN + "/profile"}).status_code == 422
        first.cookies.set(auth.cookie, secrets.token_urlsafe())
        assert first.post("/api/auth/login", headers=headers).status_code == 403
        headers["X-CSRF-Token"] = bootstrap(first)
        first.cookies.set(auth.cookie, secrets.token_urlsafe())
        assert first.post("/api/auth/logout", headers=headers).status_code == 403


def test_csrf_expires_and_multipart_is_guarded(monkeypatch):
    clock = [1000]
    monkeypatch.setattr(http_security, "time", type("Clock", (), {"time": lambda: clock[0]}))
    with TestClient(app) as client:
        token = bootstrap(client)
        headers = {"Origin": ORIGIN, "X-CSRF-Token": token}
        files = {"file": ("example.pdf", b"test", "application/pdf")}
        assert client.post("/api/requests", headers={"Origin": ORIGIN}, files=files).status_code == 403
        clock[0] += http_security.CSRF_LIFETIME
        assert client.post("/api/requests", headers=headers, files=files).status_code == 403
        headers["X-CSRF-Token"] = bootstrap(client)
        response = client.post("/api/requests", headers=headers, files=files,
                               data={"kind": "LEAVE", "start": "2026-11-27", "end": "2026-11-27"})
        assert response.status_code == 401  # CSRF passed and authentication still applies.


def test_body_limits_and_validation_redaction(monkeypatch):
    markers = [secrets.token_urlsafe(100), secrets.token_urlsafe(160)]
    with TestClient(app) as client:
        headers = {"Origin": ORIGIN, "X-CSRF-Token": bootstrap(client)}
        response = client.post("/api/auth/invitations/accept", headers=headers,
                               json={"password": markers[0], "token": markers[1]})
        assert response.status_code == 422
        assert all(marker not in response.text for marker in markers)
        assert all("input" not in item and "ctx" not in item for item in response.json()["detail"])
        monkeypatch.setattr(http_security, "JSON_LIMIT", 10)
        assert client.post("/api/auth/login", headers=headers, content=b"a" * 11).status_code == 413
        assert client.post("/api/auth/login", headers=headers,
                           content=iter([b"a" * 6, b"b" * 6])).status_code == 413
        assert client.post("/api/auth/login", headers={**headers, "Content-Length": "five"},
                           content=b"12345").status_code == 400


def test_internal_error_response_and_logs_are_sanitized(caplog):
    isolated = FastAPI()
    isolated.add_middleware(http_security.HttpSecurity, settings=security)
    marker = secrets.token_urlsafe(32)

    @isolated.get("/")
    def error():
        raise RuntimeError(marker)

    response = TestClient(isolated).get("/")
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert response.headers["cache-control"] == "no-store"
    assert marker not in caplog.text


def test_production_transport_cookie_and_headers(production_env, production_db):
    settings = load_security(production_db, production_env)
    isolated = FastAPI()
    isolated.add_middleware(http_security.HttpSecurity, settings=settings)

    @isolated.get("/api/auth/csrf")
    def csrf(request: http_security.Request):
        return request.state.csrf_response

    @isolated.post("/api/cookie")
    def clear_cookie():
        response = Response()
        response.delete_cookie(settings.cookie_name("enterprise_session"), **http_security.cookie_options(settings))
        return response

    forwarded = {"X-Forwarded-Proto": "https", "X-Enterprise-Client-IP": "203.0.113.20"}
    for peer, status in (("192.0.2.10", 200), ("192.0.2.11", 400)):
        with TestClient(isolated, base_url=PUBLIC, client=(peer, 1234)) as client:
            assert client.get("/", headers={"Host": "bad.example"}).status_code == 400
            rejected = client.get("/", headers={"X-Forwarded-Proto": "http"})
            assert rejected.status_code == 400
            assert "strict-transport-security" not in rejected.headers
            assert client.get("/", headers={"X-Forwarded-Proto": "https"}).status_code == 400
            result = client.get("/api/auth/csrf", headers={**forwarded, "X-CSRF-Bootstrap": "1"})
            assert result.status_code == status
            if status != 200:
                continue
            assert result.headers["strict-transport-security"] == "max-age=31536000"
            assert result.headers["referrer-policy"] == "no-referrer"
            assert result.headers["x-frame-options"] == "DENY"
            assert result.headers["x-content-type-options"] == "nosniff"
            assert result.headers["cache-control"] == "no-store"
            assert result.headers["permissions-policy"]
            assert "frame-ancestors 'none'" in result.headers["content-security-policy"]
            issued = result.headers["set-cookie"]
            assert issued.startswith("__Host-enterprise_csrf=")
            assert "HttpOnly" in issued and "Secure" in issued and "Path=/" in issued and "Domain" not in issued
            cleared = client.post("/api/cookie", headers={
                **forwarded, "Origin": PUBLIC, "X-CSRF-Token": result.json()["token"],
            }).headers["set-cookie"]
            assert cleared.startswith("__Host-enterprise_session=")
            assert "Max-Age=0" in cleared and "Secure" in cleared and "Path=/" in cleared
            oversized = client.post("/api/cookie", headers={
                **forwarded, "Origin": PUBLIC, "X-CSRF-Token": result.json()["token"],
            }, files={"file": ("synthetic.pdf", b"a" * http_security.JSON_LIMIT)})
            assert oversized.status_code == 413


def test_development_cookie_and_hsts():
    response = TestClient(app).get("/api/auth/csrf", headers={"X-CSRF-Bootstrap": "1"})
    cookie = response.headers["set-cookie"]
    assert cookie.startswith("enterprise_csrf=")
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Path=/api" in cookie
    assert "Secure" not in cookie and "strict-transport-security" not in response.headers


def test_cors_preflight():
    with TestClient(app) as client:
        for origin, status in ((ORIGIN, 200), ("https://foreign.example", 400)):
            response = client.options("/api/auth/login", headers={
                "Origin": origin, "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "X-CSRF-Token,Content-Type",
            })
            assert response.status_code == status
            assert response.headers.get("access-control-allow-origin") == (origin if status == 200 else None)
        response = client.post("/api/auth/login", headers={"Origin": ORIGIN})
        assert response.status_code == 403
        assert response.headers["access-control-allow-origin"] == ORIGIN
        assert response.headers["access-control-allow-credentials"] == "true"
